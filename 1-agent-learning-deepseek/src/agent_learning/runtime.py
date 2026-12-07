"""一个 150 行的 Agent Runtime：把 Loop、权限、审批、重试、预算、Trace、断点串起来。

第 1 章最后一节会逐行拆解它，并和 ``create_agent`` 对照：

* ``create_agent`` = 图 + 中间件 + 检查点（生产推荐）
* ``AgentRuntime`` = 亲手实现一遍，理解每一步到底发生了什么（学习推荐）
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    messages_from_dict,
    messages_to_dict,
)

from agent_learning.config import ARTIFACTS_DIR
from agent_learning.enterprise import (
    TransientError,
    check_tool_permission,
    retry_call,
    run_with_timeout,
)
from agent_learning.tokens import count_message_tokens
from agent_learning.tracing import Tracer

RUNTIME_DIR = ARTIFACTS_DIR / "runtime"


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class RuntimeConfig:
    max_steps: int = 8
    token_budget: int = 12000
    tool_timeout: float = 5.0
    tool_retries: int = 2
    price_in: float = 0.28
    price_out: float = 0.42
    checkpoint: bool = True


@dataclass
class RuntimeState:
    run_id: str
    task: str
    actor: str
    status: str = "RUNNING"  # RUNNING / WAITING_APPROVAL / DONE / FAILED / MAX_STEPS
    messages: list[BaseMessage] = field(default_factory=list)
    steps: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)
    pending: dict[str, Any] | None = None
    error: str | None = None
    answer: str = ""

    @property
    def cost_usd(self) -> float:
        return round(
            self.input_tokens / 1_000_000 * 0.28 + self.output_tokens / 1_000_000 * 0.42, 6
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["messages"] = messages_to_dict(self.messages)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "RuntimeState":
        payload = dict(payload)
        payload["messages"] = messages_from_dict(payload.get("messages", []))
        return cls(**payload)

    def summary(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "steps": self.steps,
            "tokens": {"in": self.input_tokens, "out": self.output_tokens},
            "cost_usd": self.cost_usd,
            "answer": self.answer[:200],
            "pending": self.pending,
            "error": self.error,
        }


class AgentRuntime:
    """最小可用的 Agent Runtime。"""

    def __init__(
        self,
        model: Any,
        tools: Sequence[Any],
        *,
        system_prompt: str = "你是一个严谨的企业业务助手，先取证再下结论。",
        actor: str = "agent",
        config: RuntimeConfig | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.model = model
        self.tools = list(tools)
        self.tool_map = {t.name: t for t in self.tools}
        self.system_prompt = system_prompt
        self.actor = actor
        self.config = config or RuntimeConfig()
        self.on_event = on_event
        self.tracer = Tracer("agent-runtime")
        self._bound = model.bind_tools(self.tools) if self.tools else model

    # -- 事件 -------------------------------------------------------------
    def _emit(self, state: RuntimeState, event_type: str, **payload: Any) -> None:
        event = {"type": event_type, "step": state.steps, "at": _now(), **payload}
        state.events.append(event)
        if self.on_event:
            self.on_event(event)

    def _checkpoint(self, state: RuntimeState) -> None:
        if not self.config.checkpoint:
            return
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        (RUNTIME_DIR / f"{state.run_id}.json").write_text(
            json.dumps(state.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )

    # -- 生命周期 ---------------------------------------------------------
    def run(self, task: str, run_id: str | None = None) -> RuntimeState:
        state = RuntimeState(run_id=run_id or f"RUN-{uuid.uuid4().hex[:8]}", task=task, actor=self.actor)
        state.messages = [SystemMessage(content=self.system_prompt), HumanMessage(content=task)]
        self._emit(state, "run_started", task=task, actor=self.actor)
        return self._loop(state)

    def resume(self, state: RuntimeState) -> RuntimeState:
        """从检查点恢复（进程重启 / 人工审批后继续）。"""
        self._emit(state, "run_resumed", status=state.status)
        return self._loop(state)

    def _loop(self, state: RuntimeState) -> RuntimeState:
        while state.status == "RUNNING" and state.steps < self.config.max_steps:
            state.steps += 1
            used = count_message_tokens(state.messages)
            if used > self.config.token_budget:
                state.status = "FAILED"
                state.error = f"token 预算超限：{used} > {self.config.token_budget}"
                self._emit(state, "budget_exceeded", used=used)
                break

            with self.tracer.span("model_call", kind="llm", step=state.steps, tokens=used):
                response = self._bound.invoke(state.messages)
            state.input_tokens += used
            state.output_tokens += count_message_tokens([response])
            state.messages.append(response)
            self._emit(
                state,
                "assistant",
                content=str(response.content)[:300],
                tool_calls=[c["name"] for c in getattr(response, "tool_calls", [])],
            )

            calls = getattr(response, "tool_calls", []) or []
            if not calls:
                state.answer = str(response.content)
                state.status = "DONE"
                self._emit(state, "run_finished", answer=state.answer[:200])
                break

            halted = self._execute_calls(state, calls)
            if halted:
                break

        if state.status == "RUNNING":
            state.status = "MAX_STEPS"
            state.error = f"达到最大步数 {self.config.max_steps}"
            self._emit(state, "max_steps", steps=state.steps)

        self._checkpoint(state)
        return state

    # -- 工具执行 ---------------------------------------------------------
    def _execute_calls(self, state: RuntimeState, calls: list[dict[str, Any]]) -> bool:
        for call in calls:
            name, args = call["name"], call.get("args", {})
            tool = self.tool_map.get(name)
            if tool is None:
                state.messages.append(
                    ToolMessage(content=f"工具 {name} 不存在", tool_call_id=call["id"], name=name)
                )
                continue

            verdict = check_tool_permission(state.actor, name, args)
            self._emit(state, "permission", tool=name, role=verdict["role"], verdict=verdict["reason"])

            if not verdict["allowed"]:
                state.messages.append(
                    ToolMessage(content=f"权限拒绝：{verdict['reason']}", tool_call_id=call["id"], name=name)
                )
                continue

            if verdict["needs_approval"]:
                state.status = "WAITING_APPROVAL"
                state.pending = {
                    "tool": name,
                    "args": args,
                    "tool_call_id": call["id"],
                    "approver_role": verdict["approver_role"],
                    "reason": verdict["reason"],
                }
                self._emit(state, "approval_required", **state.pending)
                self._checkpoint(state)
                return True

            state.messages.append(self._invoke_tool(state, tool, name, args, call["id"]))
        return False

    def _invoke_tool(
        self, state: RuntimeState, tool: Any, name: str, args: dict[str, Any], call_id: str
    ) -> ToolMessage:
        with self.tracer.span(f"tool:{name}", kind="tool", tool=name, args=json.dumps(args, ensure_ascii=False)):
            attempt_holder: dict[str, int] = {}

            def _call() -> Any:
                result = run_with_timeout(lambda: tool.invoke(args), seconds=self.config.tool_timeout)
                if result["timed_out"]:
                    raise TransientError(f"工具 {name} 超时 {self.config.tool_timeout}s")
                return result["value"]

            try:
                value, attempts = retry_call(_call, attempts=self.config.tool_retries + 1)
                attempt_holder["attempts"] = attempts
                content = json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value
                self._emit(state, "tool_result", tool=name, attempts=attempts, ok=True)
                return ToolMessage(content=content, tool_call_id=call_id, name=name)
            except Exception as exc:  # noqa: BLE001
                self._emit(state, "tool_error", tool=name, error=str(exc))
                return ToolMessage(content=f"工具执行失败：{exc}", tool_call_id=call_id, name=name)

    # -- 审批 -------------------------------------------------------------
    def approve(self, state: RuntimeState, approved: bool = True, note: str = "") -> RuntimeState:
        """审批后继续执行：approved=True 执行挂起工具，False 则回绝并让模型继续。"""
        if state.status != "WAITING_APPROVAL" or not state.pending:
            raise RuntimeError("当前没有待审批操作")
        pending = state.pending
        self._emit(state, "approval_decided", approved=approved, note=note, tool=pending["tool"])
        state.pending = None
        state.status = "RUNNING"
        tool = self.tool_map[pending["tool"]]
        if approved:
            message = self._invoke_tool(state, tool, pending["tool"], pending["args"], pending["tool_call_id"])
        else:
            message = ToolMessage(
                content=f"人工审批拒绝：{note or '未说明原因'}。请调整方案后再试。",
                tool_call_id=pending["tool_call_id"],
                name=pending["tool"],
            )
        state.messages.append(message)
        return self._loop(state)


# ---------------------------------------------------------------------------
# 便捷入口
# ---------------------------------------------------------------------------


def load_state(run_id: str) -> RuntimeState:
    path = RUNTIME_DIR / f"{run_id}.json"
    return RuntimeState.from_dict(json.loads(path.read_text(encoding="utf-8")))


def list_runs() -> list[str]:
    if not RUNTIME_DIR.exists():
        return []
    return sorted(p.stem for p in RUNTIME_DIR.glob("*.json"))


def default_runtime(model: Any = None, actor: str = "U-1001", tools: Sequence[Any] | None = None) -> AgentRuntime:
    from agent_learning.models import get_model
    from agent_learning.tools import ECOM_TOOLS

    return AgentRuntime(
        model=model or get_model(),
        tools=tools or ECOM_TOOLS,
        actor=actor,
        system_prompt=(
            "你是电商履约 Agent。先查订单、库存、生产工单与知识库，再给方案；"
            "所有写操作必须先申请审批，不允许自行退款或改单。"
        ),
    )


__all__ = ["AgentRuntime", "RuntimeConfig", "RuntimeState", "load_state", "list_runs", "default_runtime"]
