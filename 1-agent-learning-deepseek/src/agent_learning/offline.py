"""离线确定性模型 + 哈希向量，让全部教程在没有 API Key 时也能跑通。

这里实现的两个东西，本身就是很好的学习材料：

* ``FakeChatModel``：一个可以"脚本化 / 规则化 / 自动工具调用"的 ChatModel，
  用来观察 Agent Loop 的真实消息序列（每一步 AIMessage / ToolMessage 都可打印）。
* ``HashingEmbeddings``：字符 n-gram 哈希向量，替代真实 Embedding 做离线检索。

⚠️ 它们只用于**教学与测试**，不能替代真实 LLM 的语义能力。
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field, PrivateAttr

# ---------------------------------------------------------------------------
# 文本特征
# ---------------------------------------------------------------------------

_CJK = r"\u4e00-\u9fff"
_TOKEN_RE = re.compile(rf"[{_CJK}]|[A-Za-z0-9_]+")
_ID_RE = re.compile(r"[A-Z]{2,6}[-_]?\d{3,}")
_NUM_RE = re.compile(r"\d+")


def bigrams(text: str) -> list[str]:
    """中文按字 bigram + 英文按词，做轻量特征。"""
    tokens = _TOKEN_RE.findall(text.lower())
    out: list[str] = []
    for i, tok in enumerate(tokens):
        out.append(tok)
        if i + 1 < len(tokens):
            out.append(tok + tokens[i + 1])
    return out


def _hash_index(token: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % dim, 1.0 if (value >> 63) & 1 else -1.0


# ---------------------------------------------------------------------------
# 哈希向量
# ---------------------------------------------------------------------------


class HashingEmbeddings(Embeddings):
    """确定性、零依赖、可离线运行的 Embedding。

    用 2-gram 特征 + 带符号哈希映射到固定维度，再做 L2 归一化，
    因此余弦相似度 ≈ 词面重合度，足够演示"向量检索"的完整链路。
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        counts: dict[str, int] = {}
        for tok in bigrams(text):
            counts[tok] = counts.get(tok, 0) + 1
        for tok, tf in counts.items():
            idx, sign = _hash_index(tok, self.dim)
            vec[idx] += sign * (1.0 + __import__("math").log(tf))
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


# ---------------------------------------------------------------------------
# 消息构造工具
# ---------------------------------------------------------------------------


def _as_message(spec: Any) -> AIMessage:
    """把 str / dict / AIMessage 统一成 AIMessage。"""
    if isinstance(spec, AIMessage):
        return spec
    if isinstance(spec, str):
        return AIMessage(content=spec)
    if isinstance(spec, dict):
        calls = []
        for i, call in enumerate(spec.get("tool_calls", [])):
            calls.append(
                {
                    "name": call["name"],
                    "args": call.get("args", {}),
                    "id": call.get("id") or f"call_{name_hash(call['name'])}_",
                    "type": "tool_call",
                }
            )
        return AIMessage(content=spec.get("content", ""), tool_calls=calls)
    raise TypeError(f"无法把 {spec!r} 转成 AIMessage")


def name_hash(text: str) -> str:
    return hashlib.blake2b(text.encode(), digest_size=4).hexdigest()


def _last_human_text(messages: Sequence[BaseMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


def _tool_schema(tool: Any) -> dict[str, Any]:
    schema = getattr(tool, "args_schema", None)
    if schema is not None and hasattr(schema, "model_json_schema"):
        return schema.model_json_schema()
    args = getattr(tool, "args", None)
    return args if isinstance(args, dict) else {}


_SERVICE_RE = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)+")


def _guess_args(tool: Any, text: str) -> dict[str, Any] | None:
    """从用户自然语言里抠出工具参数，够用即可。"""
    schema = _tool_schema(tool)
    props: dict[str, Any] = schema.get("properties", {})
    required: list[str] = schema.get("required") or []
    args: dict[str, Any] = {}
    ids = _ID_RE.findall(text.upper())
    # 先去掉订单号之类的 ID，避免把 SO20240512001 里的数字当成金额/数量
    text_without_ids = _ID_RE.sub(" ", text)
    nums = _NUM_RE.findall(text_without_ids)
    for field in required:
        spec = props.get(field, {})
        ftype = spec.get("type", "string")
        enum = spec.get("enum")
        if enum:
            for candidate in enum:
                if str(candidate).lower() in text.lower():
                    args[field] = candidate
                    break
            continue
        if ftype in {"integer", "number"}:
            if nums:
                args[field] = int(nums[0]) if ftype == "integer" else float(nums[0])
        elif ftype == "boolean":
            args[field] = True
        else:
            lowered = field.lower()
            if ids and ("id" in lowered or "code" in lowered or "no" in lowered):
                args[field] = ids[0]
            elif ids:
                args[field] = ids[0]
            elif lowered in {"service", "target", "team", "name"} and _SERVICE_RE.search(text):
                args[field] = _SERVICE_RE.search(text).group(0)
            else:
                args[field] = text[:80]
    if not required and props:
        return {}
    return args or None


_META_TOOLS = {"task", "write_todos", "read_file", "write_file", "edit_file", "ls", "glob", "grep"}

_ID_FIELD_BONUS = {
    "ALERT": ("alert_id",),
    "SO": ("order_id",),
    "WO": ("work_order",),
    "SKU": ("sku",),
}


def _pick_tool(tools: Sequence[Any], text: str) -> Any | None:
    if not tools:
        return None
    text_feats = set(bigrams(text))
    upper = text.upper()
    best, best_score = None, float("-inf")
    for tool in tools:
        desc = f"{getattr(tool, 'name', '')} {getattr(tool, 'description', '')}"
        score = len(text_feats & set(bigrams(desc)))
        props = set(_tool_schema(tool).get("properties", {}))
        for prefix, fields in _ID_FIELD_BONUS.items():
            if prefix in upper and props & set(fields):
                score += 5
        if getattr(tool, "name", "") in _META_TOOLS:
            score -= 1
        if score > best_score:
            best, best_score = tool, score
    return best


# ---------------------------------------------------------------------------
# 离线 ChatModel
# ---------------------------------------------------------------------------


class FakeChatModel(BaseChatModel):
    """确定性的本地 ChatModel。

    三种工作方式（优先级从高到低）：

    1. ``script``：逐步脚本，第 n 次调用返回第 n 条预设消息；
    2. ``rules``：``[(判定函数, 回复)]``，按顺序匹配最后一条消息；
    3. ``smart=True``：自动从用户的自然语言里挑工具、填参数，
       拿到 ToolMessage 后生成总结 —— 足以让 ``create_agent`` 真正跑起来。
    """

    model_name: str = "fake-chat-model"
    script: list[Any] = Field(default_factory=list)
    rules: list[Any] = Field(default_factory=list)
    default_reply: str = "[离线模拟] 我已收到你的问题，并完成了本轮推理。"
    smart: bool = True
    max_loops: int = 4

    _cursor: int = PrivateAttr(default=0)

    # -- 基础接口 ---------------------------------------------------------
    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model_name": self.model_name}

    def reset(self) -> FakeChatModel:
        """重置脚本游标，方便同一个 Notebook 里复用。"""
        self._cursor = 0
        return self

    @property
    def call_count(self) -> int:
        return self._cursor

    def bind_tools(  # type: ignore[override]
        self, tools: Sequence[Any], *, tool_choice: str | None = None, **kwargs: Any
    ):
        specs = list(tools)
        return self.bind(bound_tools=specs, tool_choice=tool_choice, **kwargs)

    # -- 生成 -------------------------------------------------------------
    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        tools = list(kwargs.get("bound_tools") or [])
        message = self._respond(messages, tools, kwargs)
        self._cursor += 1
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _respond(
        self, messages: list[BaseMessage], tools: list[Any], kwargs: dict[str, Any]
    ) -> AIMessage:
        # 1) 脚本
        if self.script:
            idx = min(self._cursor, len(self.script) - 1)
            return _as_message(self.script[idx])

        # 2) 规则
        for rule in self.rules:
            predicate, reply = rule[0], rule[1]
            if predicate(messages, tools):
                return _as_message(reply(messages, tools) if callable(reply) else reply)

        # 3) 自动工具调用
        if self.smart and tools:
            return self._smart_step(messages, tools)

        # 4) 兜底
        text = _last_human_text(messages)
        return AIMessage(content=f"{self.default_reply}\n\n（你的输入：{text[:80]}）")

    def _smart_step(self, messages: list[BaseMessage], tools: list[Any]) -> AIMessage:
        last = messages[-1]
        rounds = sum(1 for m in messages if isinstance(m, AIMessage) and m.tool_calls)
        if isinstance(last, ToolMessage):
            return AIMessage(
                content=(
                    f"[离线模拟] 工具 `{last.name}` 返回：\n{last.content}\n\n"
                    "基于以上工具结果，我完成了本轮判断与回答。"
                )
            )
        if rounds >= self.max_loops:
            return AIMessage(content="[离线模拟] 已达到最大工具轮次，直接给出结论。")
        text = _last_human_text(messages)
        tool = _pick_tool(tools, text)
        if tool is None:
            return AIMessage(content=self.default_reply)
        args = _guess_args(tool, text)
        if args is None:
            return AIMessage(content=f"[离线模拟] 我在思考是否需要调用 {tool.name}，但信息不足。")
        return AIMessage(
            content="",
            tool_calls=[
                {"name": tool.name, "args": args, "id": f"call_{name_hash(tool.name)}_{self._cursor}"}
            ],
        )

    # -- 结构化输出 -------------------------------------------------------
    def with_structured_output(  # type: ignore[override]
        self,
        schema: Any = None,
        *,
        method: str = "json_schema",
        include_raw: bool = False,
        **kwargs: Any,
    ):
        from langchain_core.runnables import RunnableLambda

        model = self

        def _call(input_: Any) -> Any:
            message = model.invoke(input_)
            raw_text = message.content if isinstance(message.content, str) else str(message.content)
            payload: Any
            try:
                payload = json.loads(_extract_json(raw_text))
            except Exception:
                payload = _fallback_payload(schema)
            parsed = _validate(schema, payload)
            if include_raw:
                return {"raw": message, "parsed": parsed, "parsing_error": None}
            return parsed

        return RunnableLambda(_call)


def _extract_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start > 0:
        text = text[start:]
    return text


def _fallback_payload(schema: Any) -> Any:
    if schema is None:
        return {}
    try:
        json_schema = schema.model_json_schema() if hasattr(schema, "model_json_schema") else schema
        return _example_from_schema(json_schema)
    except Exception:
        return {}


def _example_from_schema(schema: dict[str, Any]) -> Any:
    if not isinstance(schema, dict):
        return None
    if "properties" in schema:
        return {k: _example_from_schema(v) for k, v in schema["properties"].items()}
    if schema.get("type") == "array":
        return [_example_from_schema(schema.get("items", {}))]
    return {"string": "", "integer": 0, "number": 0.0, "boolean": False}.get(
        schema.get("type", "string"), None
    )


def _validate(schema: Any, payload: Any) -> Any:
    if schema is None:
        return payload
    try:
        if hasattr(schema, "model_validate"):
            return schema.model_validate(payload)
    except Exception:
        return _fallback_payload(schema) if hasattr(schema, "model_validate") else payload
    return payload


# ---------------------------------------------------------------------------
# 便捷工厂
# ---------------------------------------------------------------------------


def scripted_model(*steps: Any, **kwargs: Any) -> FakeChatModel:
    """按顺序返回预设消息的模型：``scripted_model("先想", {"tool_calls": [...]}, "再答")``。"""
    return FakeChatModel(script=list(steps), smart=False, **kwargs)


def tool_then_answer(tool_name: str, args: dict[str, Any], answer: str, **kwargs: Any):
    """最常用的两步脚本：调用一次工具，然后给出最终答案。"""
    return scripted_model({"content": "", "tool_calls": [{"name": tool_name, "args": args}]}, answer, **kwargs)


def json_model(payload: Any, **kwargs: Any) -> FakeChatModel:
    """直接返回 JSON 的模型，用于演示结构化输出。"""
    return scripted_model(json.dumps(payload, ensure_ascii=False), **kwargs)


def rule_model(rules: Iterable[tuple[Callable[..., bool], Any]], default: str = "", **kwargs: Any):
    return FakeChatModel(rules=list(rules), default_reply=default, smart=False, **kwargs)


__all__ = [
    "FakeChatModel",
    "HashingEmbeddings",
    "bigrams",
    "scripted_model",
    "tool_then_answer",
    "json_model",
    "rule_model",
]
