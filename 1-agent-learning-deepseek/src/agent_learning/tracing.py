"""可观测性：Span 树 + LangChain 回调适配 + 结构化日志。

一次 Agent 运行的完整链路（模型调用 / 工具调用 / 检索 / 审批）都应被记录，
出问题时能回答三个问题：**谁在什么时候、花了多少 token、卡在哪一步**。
"""

from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterator

from langchain_core.callbacks import BaseCallbackHandler

_CURRENT_SPAN: ContextVar["Span | None"] = ContextVar("current_span", default=None)


# ---------------------------------------------------------------------------
# Span
# ---------------------------------------------------------------------------


@dataclass
class Span:
    name: str
    kind: str = "generic"
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    parent_id: str | None = None
    start: float = field(default_factory=time.perf_counter)
    end: float | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    @property
    def duration_ms(self) -> float:
        end = self.end if self.end is not None else time.perf_counter()
        return round((end - self.start) * 1000, 2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "kind": self.kind,
            "start": self.start,
            "duration_ms": self.duration_ms,
            "attributes": self.attributes,
            "events": self.events,
            "error": self.error,
        }


class Tracer:
    """极简 Trace 收集器：支持嵌套 span、事件、导出 JSON 与树形展示。"""

    def __init__(self, name: str = "run") -> None:
        self.name = name
        self.spans: list[Span] = []
        self.started_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    @contextmanager
    def span(self, name: str, kind: str = "generic", **attributes: Any) -> Iterator[Span]:
        parent = _CURRENT_SPAN.get()
        span = Span(name=name, kind=kind, parent_id=parent.span_id if parent else None)
        span.attributes.update(attributes)
        self.spans.append(span)
        token = _CURRENT_SPAN.set(span)
        try:
            yield span
        except Exception as exc:  # noqa: BLE001
            span.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            span.end = time.perf_counter()
            _CURRENT_SPAN.reset(token)

    def add_event(self, name: str, **payload: Any) -> None:
        span = _CURRENT_SPAN.get()
        if span:
            span.events.append({"name": name, "payload": payload, "at": round(span.duration_ms, 2)})

    # -- 展示 -------------------------------------------------------------
    def roots(self) -> list[Span]:
        return [s for s in self.spans if s.parent_id is None]

    def children(self, span: Span) -> list[Span]:
        return [s for s in self.spans if s.parent_id == span.span_id]

    def render(self) -> str:
        lines: list[str] = [f"TRACE {self.name}  spans={len(self.spans)}"]

        def walk(span: Span, depth: int = 0) -> None:
            flag = " ✗" if span.error else ""
            attrs = " ".join(f"{k}={v}" for k, v in span.attributes.items() if k in {"model", "tool", "tokens", "status", "docs"})
            lines.append(
                f"{'  ' * depth}├─ [{span.kind}] {span.name} {span.duration_ms}ms{flag}"
                + (f"  {attrs}" if attrs else "")
            )
            for event in span.events:
                lines.append(f"{'  ' * (depth + 1)}· {event['name']} {json.dumps(event['payload'], ensure_ascii=False)[:100]}")
            for child in self.children(span):
                walk(child, depth + 1)

        for root in self.roots():
            walk(root)
        return "\n".join(lines)

    def summary(self) -> dict[str, Any]:
        by_kind: dict[str, int] = {}
        tokens = {"input": 0, "output": 0}
        for span in self.spans:
            by_kind[span.kind] = by_kind.get(span.kind, 0) + 1
            tokens["input"] += int(span.attributes.get("input_tokens", 0) or 0)
            tokens["output"] += int(span.attributes.get("output_tokens", 0) or 0)
        return {
            "run": self.name,
            "started_at": self.started_at,
            "spans": len(self.spans),
            "by_kind": by_kind,
            "errors": [s.name for s in self.spans if s.error],
            "total_duration_ms": round(sum(s.duration_ms for s in self.roots()), 2),
            "tokens": tokens,
        }

    def to_json(self) -> str:
        return json.dumps(
            {"name": self.name, "started_at": self.started_at, "spans": [s.to_dict() for s in self.spans]},
            ensure_ascii=False,
            indent=2,
        )

    def save(self, path) -> None:
        from pathlib import Path

        Path(path).write_text(self.to_json(), encoding="utf-8")


# ---------------------------------------------------------------------------
# LangChain 回调 → Span
# ---------------------------------------------------------------------------


class TraceCallbackHandler(BaseCallbackHandler):
    """把 LangChain / LangGraph 的模型与工具事件写进 Tracer。"""

    def __init__(self, tracer: Tracer) -> None:
        self.tracer = tracer
        self._starts: dict[Any, float] = {}

    # 模型 ---------------------------------------------------------------
    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):  # noqa: ANN001
        model = (serialized or {}).get("kwargs", {}).get("model_name") or (serialized or {}).get("name", "llm")
        span = Span(name=f"llm:{model}", kind="llm", span_id=str(run_id)[:8])
        span.attributes["model"] = model
        span.attributes["messages"] = sum(len(batch) for batch in messages)
        self.tracer.spans.append(span)
        self._starts[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):  # noqa: ANN001
        span = self._find(run_id)
        if span:
            usage = {}
            try:
                usage = response.llm_output.get("token_usage", {}) or {}
            except Exception:  # noqa: BLE001
                usage = {}
            span.attributes["input_tokens"] = usage.get("prompt_tokens", 0)
            span.attributes["output_tokens"] = usage.get("completion_tokens", 0)
            span.end = time.perf_counter()

    def on_llm_error(self, error, *, run_id, **kwargs):  # noqa: ANN001
        span = self._find(run_id)
        if span:
            span.error = str(error)
            span.end = time.perf_counter()

    # 工具 ---------------------------------------------------------------
    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):  # noqa: ANN001
        name = (serialized or {}).get("name", "tool")
        span = Span(name=f"tool:{name}", kind="tool", span_id=str(run_id)[:8])
        span.attributes["tool"] = name
        span.attributes["input"] = input_str[:120]
        self.tracer.spans.append(span)
        self._starts[run_id] = time.perf_counter()

    def on_tool_end(self, output, *, run_id, **kwargs):  # noqa: ANN001
        span = self._find(run_id)
        if span:
            span.attributes["output"] = str(output)[:160]
            span.end = time.perf_counter()

    def on_tool_error(self, error, *, run_id, **kwargs):  # noqa: ANN001
        span = self._find(run_id)
        if span:
            span.error = str(error)
            span.end = time.perf_counter()

    # 链路 ---------------------------------------------------------------
    def on_chain_start(self, serialized, inputs, *, run_id, **kwargs):  # noqa: ANN001
        name = (serialized or {}).get("name") or "chain"
        metadata = kwargs.get("metadata") or {}
        node = metadata.get("langgraph_node") if isinstance(metadata, dict) else None
        if node:
            name = node
        if name in {"LangGraph", "RunnableSequence"}:
            return
        span = Span(name=name, kind="chain", span_id=str(run_id)[:8])
        self.tracer.spans.append(span)
        self._starts[run_id] = time.perf_counter()

    def on_chain_end(self, outputs, *, run_id, **kwargs):  # noqa: ANN001
        span = self._find(run_id)
        if span:
            span.end = time.perf_counter()

    def _find(self, run_id) -> Span | None:  # noqa: ANN001
        key = str(run_id)[:8]
        for span in reversed(self.tracer.spans):
            if span.span_id == key:
                return span
        return None


# ---------------------------------------------------------------------------
# 结构化日志
# ---------------------------------------------------------------------------


def log_event(level: str, message: str, **fields: Any) -> str:
    """输出一行 JSON 日志（便于采集到 ELK / Loki）。"""
    payload = {
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds"),
        "level": level,
        "msg": message,
        **fields,
    }
    return json.dumps(payload, ensure_ascii=False, default=str)


__all__ = ["Span", "Tracer", "TraceCallbackHandler", "log_event"]
