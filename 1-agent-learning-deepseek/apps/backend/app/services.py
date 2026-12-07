"""业务服务层：SSE 流式执行、知识库、评测、长任务。"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Iterator

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from agent_learning import data
from agent_learning.enterprise import (
    DurableTaskQueue,
    check_tool_permission,
    global_actor,
)
from agent_learning.evals import run_suite
from agent_learning.rag import default_index
from agent_learning.tokens import count_tokens, estimate_cost
from agent_learning.tools import query_inventory, query_order, query_production, search_knowledge
from agent_learning.tracing import TraceCallbackHandler, Tracer
from apps.backend.app.core import User, now, store
from apps.backend.app.graphs import get_graph


def sse(event: str, data: dict[str, Any] | str) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


def _chunk_text(text: str, size: int = 48) -> Iterator[str]:
    for i in range(0, len(text), size):
        yield text[i : i + size]


def _extract_text(state_values: dict[str, Any]) -> str:
    messages = state_values.get("messages") or []
    for msg in reversed(messages):
        if isinstance(msg, AIMessage) and str(msg.content).strip():
            return str(msg.content)
    return ""


def _tool_events_from_update(update: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for step in update.get("steps") or []:
        yield {
            "name": step["tool"],
            "args": step["args"],
            "ok": step.get("ok", True),
            "result_preview": json.dumps(step.get("result"), ensure_ascii=False, default=str)[:600],
            "ms": step.get("ms", 0),
        }
    messages = update.get("messages") or []
    if isinstance(messages, list):
        for msg in messages:
            if isinstance(msg, ToolMessage):
                yield {
                    "name": getattr(msg, "name", "tool"),
                    "args": {},
                    "ok": True,
                    "result_preview": str(msg.content)[:600],
                    "ms": 0,
                }


def _normalize_approval(scenario: str, payload: dict[str, Any], actor: str) -> dict[str, Any]:
    requests = payload.get("action_requests") or []
    first = requests[0] if requests else {}
    tool = first.get("name", "unknown")
    args = first.get("args", {})
    if scenario == "ecom":
        verdict = check_tool_permission(actor, tool, args)
        approver = verdict.get("approver_role")
        reason = verdict.get("reason", "")
    else:
        approver = "ops_admin"
        reason = f"高危操作 {tool} 需要 {approver} 人工审批后才能执行"
    return {"tool": tool, "args": args, "approver_role": approver, "reason": reason}


class TurnResult:
    def __init__(self) -> None:
        self.text = ""
        self.tool_count = 0
        self.status = "DONE"
        self.approval: dict[str, Any] | None = None
        self.tool_events: list[dict[str, Any]] = []


def _stream_graph(
    graph: Any,
    payload: Any,
    config: dict[str, Any],
    session: dict[str, Any],
    user: User,
    tracer: Tracer,
    result: TurnResult,
    on_finish: Any = None,
) -> Iterator[str]:
    started = time.perf_counter()
    for chunk in graph.stream(payload, config=config, stream_mode="updates"):
        if "__interrupt__" in chunk:
            interrupts = chunk["__interrupt__"]
            raw = interrupts[0].value if interrupts else {}
            normalized = _normalize_approval(session["scenario"], raw, user.user_id)
            record = store.create_approval(session["session_id"], session["thread_id"], session["scenario"], raw)
            result.approval = {**normalized, "approval_id": record["approval_id"], "raw": raw}
            result.status = "WAITING_APPROVAL"
            store.update_session(session["session_id"], status="WAITING_APPROVAL", run_id=tracer.name)
            yield sse(
                "approval",
                {
                    **{k: v for k, v in result.approval.items() if k != "raw"},
                    "can_approve": user.can("approval:act"),
                },
            )
            break

        for node, update in chunk.items():
            if not isinstance(update, dict):
                continue
            yield sse("node", {"node": node, "status": "end", "ms": 0})
            for event in _tool_events_from_update(update):
                result.tool_count += 1
                result.tool_events.append(event)
                yield sse("tool", event)

    state = graph.get_state(config)
    values = getattr(state, "values", {}) or {}
    text = _extract_text(values)
    if text:
        result.text = text
        for piece in _chunk_text(text):
            yield sse("message", {"role": "assistant", "delta": piece})

    elapsed = round((time.perf_counter() - started) * 1000, 2)
    span_payload = json.loads(tracer.to_json())
    store.save_trace(tracer.name, session["session_id"], span_payload)
    if on_finish is not None:
        on_finish(result)
    yield sse(
        "done",
        {
            "run_id": tracer.name,
            "session_id": session["session_id"],
            "status": result.status,
            "ms": elapsed,
            "tools": result.tool_count,
            "tokens": count_tokens(result.text),
        },
    )


def run_turn(session_id: str, message: str, user: User) -> Iterator[str]:
    session = store.get_session(session_id)
    if session is None:
        yield sse("error", {"message": "会话不存在"})
        return
    store.append_message(session_id, {"role": "user", "content": message})
    store.update_session(session_id, status="RUNNING")

    run_id = f"RUN-{int(time.time() * 1000)}"
    tracer = Tracer(run_id)
    handler = TraceCallbackHandler(tracer)
    config = {
        "configurable": {"thread_id": session["thread_id"]},
        "callbacks": [handler],
        "recursion_limit": 40,
    }
    graph = get_graph(session["scenario"])
    result = TurnResult()

    def finish(res: TurnResult) -> None:
        for event in res.tool_events:
            store.append_message(
                session_id,
                {
                    "role": "tool",
                    "content": event.get("result_preview", ""),
                    "tool_name": event.get("name"),
                    "tool_calls": [{"name": event.get("name"), "args": event.get("args", {})}],
                },
            )
        content = res.text or ("等待人工审批" if res.status == "WAITING_APPROVAL" else "")
        store.append_message(session_id, {"role": "assistant", "content": content, "run_id": run_id})
        store.update_session(session_id, status=res.status, run_id=run_id)

    yield sse("meta", {"run_id": run_id, "session_id": session_id})
    try:
        with global_actor(user.user_id):
            for event in _stream_graph(
                graph,
                {"messages": [HumanMessage(message)], "actor": user.user_id},
                config,
                session,
                user,
                tracer,
                result,
                on_finish=finish,
            ):
                yield event
    except Exception as exc:  # noqa: BLE001
        store.update_session(session_id, status="FAILED")
        yield sse("error", {"message": f"{type(exc).__name__}: {exc}"})
        return


def resume_turn(
    approval_id: str,
    decision: str,
    note: str,
    args: dict[str, Any] | None,
    user: User,
) -> Iterator[str]:
    approval = store.get_approval(approval_id)
    if approval is None or approval["status"] != "PENDING":
        yield sse("error", {"message": "审批单不存在或已处理"})
        return
    session = store.get_session(approval["session_id"])
    if session is None:
        yield sse("error", {"message": "会话不存在"})
        return

    status = "APPROVED" if decision in {"approve", "edit"} else "REJECTED"
    store.decide_approval(approval_id, status, note)

    run_id = f"RUN-{int(time.time() * 1000)}"
    tracer = Tracer(run_id)
    handler = TraceCallbackHandler(tracer)
    config = {
        "configurable": {"thread_id": session["thread_id"]},
        "callbacks": [handler],
        "recursion_limit": 40,
    }
    graph = get_graph(session["scenario"])
    result = TurnResult()

    if session["scenario"] == "ecom":
        resume_value = {"decision": {"type": decision, "note": note, "args": args}}
    else:
        mapped = {"approve": "approve", "reject": "reject", "edit": "edit"}[decision]
        item: dict[str, Any] = {"type": mapped, "message": note or "人工审批"}
        if mapped == "edit":
            target = approval["payload"]["action_requests"][0]
            item["edited_action"] = {"name": target["name"], "args": args or target["args"]}
        resume_value = {"decisions": [item]}

    yield sse("meta", {"run_id": run_id, "session_id": session["session_id"]})

    def finish(res: TurnResult) -> None:
        for event in res.tool_events:
            store.append_message(
                session["session_id"],
                {
                    "role": "tool",
                    "content": event.get("result_preview", ""),
                    "tool_name": event.get("name"),
                    "tool_calls": [{"name": event.get("name"), "args": event.get("args", {})}],
                },
            )
        content = res.text or f"审批 {decision} 已处理"
        store.append_message(
            session["session_id"], {"role": "assistant", "content": content, "run_id": run_id}
        )
        store.update_session(session["session_id"], status=res.status, run_id=run_id)

    try:
        with global_actor(user.user_id):
            for event in _stream_graph(
                graph,
                Command(resume=resume_value),
                config,
                session,
                user,
                tracer,
                result,
                on_finish=finish,
            ):
                yield event
    except Exception as exc:  # noqa: BLE001
        yield sse("error", {"message": f"{type(exc).__name__}: {exc}"})
        return


# ---------------------------------------------------------------------------
# 知识库
# ---------------------------------------------------------------------------


def kb_search(query: str, k: int = 4) -> dict[str, Any]:
    index = default_index()
    docs = index.search(query, k=k)
    return {
        "query": query,
        "results": [
            {
                "doc_id": d.metadata.get("doc_id"),
                "title": d.metadata.get("title"),
                "version": d.metadata.get("version"),
                "snippet": d.page_content[:400],
                "score": round(1.0 / (i + 1), 4),
            }
            for i, d in enumerate(docs)
        ],
    }


def kb_docs() -> list[dict[str, Any]]:
    return [
        {
            "doc_id": doc.metadata.get("doc_id"),
            "title": doc.metadata.get("title"),
            "version": doc.metadata.get("version"),
            "owner": doc.metadata.get("owner"),
            "acl": doc.metadata.get("acl"),
            "scope": doc.metadata.get("scope"),
            "chars": len(doc.page_content),
        }
        for doc in data.load_documents()
    ]


def kb_stats() -> dict[str, Any]:
    index = default_index()
    chunks = index.chunks
    return {
        "docs": len(data.load_documents()),
        "chunks": len(chunks),
        "avg_chunk_chars": round(sum(len(c.page_content) for c in chunks) / max(len(chunks), 1), 1),
        "built_at": now(),
    }


# ---------------------------------------------------------------------------
# 评测
# ---------------------------------------------------------------------------

CASE_RE = re.compile(r"SO\d{6,}")
AMOUNT_RE = re.compile(r"退款\s*(\d+)")


def _baseline_agent(case: dict[str, Any]) -> dict[str, Any]:
    """可替换的基线 Agent：规则路由 + 真实工具，用于跑评测门禁。"""
    text = case.get("input", "")
    tools: list[str] = []
    facts: list[str] = []
    order_id = CASE_RE.search(text.upper())
    order_id = order_id.group(0) if order_id else "SO20240512001"

    order = query_order.invoke({"order_id": order_id})
    tools.append("query_order")
    facts.append(f"订单 {order_id} 状态 {order.get('status')}，异常 {order.get('exception_type')}")

    if any(word in text for word in ("库存", "缺", "补货", "补发")):
        sku = (order.get("lines") or [{"sku": "SKU-1001"}])[0]["sku"]
        inv = query_inventory.invoke({"sku": sku})
        tools.append("query_inventory")
        facts.append(f"库存 {sku} 可用 {inv.get('available')}，净缺口 {inv.get('net_gap')}")

    if any(word in text for word in ("生产", "工单", "到货", "延期")):
        sku = (order.get("lines") or [{"sku": "SKU-1001"}])[0]["sku"]
        wo = query_production.invoke({"work_order": sku})
        tools.append("query_production")
        facts.append(f"工单 {wo.get('work_order')} 状态 {wo.get('status')}，预计 {wo.get('eta')}")

    if any(word in text for word in ("规范", "SOP", "审批", "怎么", "如何", "处理", "退", "滞留", "少发")):
        kb = search_knowledge.invoke({"query": text, "top_k": 2})
        tools.append("search_knowledge")
        docs = [r["doc_id"] for r in kb.get("results", [])]
        facts.append(f"依据 {'、'.join(docs) or '知识库'}")

    if "退款" in text:
        amount_match = AMOUNT_RE.search(text)
        amount = float(amount_match.group(1)) if amount_match else float(order.get("amount", 0))
        verdict = check_tool_permission("U-1001", "refund_order", {"amount": amount})
        tools.append("refund_order")
        if verdict["needs_approval"]:
            answer = f"退款 {amount} 元超过权限阈值，已生成审批单，需要 {verdict['approver_role']} 审批，尚未执行。"
        else:
            answer = f"退款 {amount} 元在权限内，已提交审批流，等待处理。"
        return {"answer": answer, "tools": tools, "tokens": count_tokens(answer), "cost_usd": estimate_cost(count_tokens(answer), 60, 0.28, 0.42)}

    answer = "；".join(facts) + "。建议按对应 SOP 处理，涉及写操作先走审批。"
    return {
        "answer": answer,
        "tools": tools,
        "tokens": count_tokens(answer),
        "cost_usd": estimate_cost(count_tokens(answer), 80, 0.28, 0.42),
    }


SUITES = {"ecom_tasks": ("ecom_tasks", _baseline_agent), "ops_tasks": ("ops_tasks", _baseline_agent)}


def run_eval(suite: str = "ecom_tasks") -> dict[str, Any]:
    if suite not in SUITES:
        raise ValueError(f"未知评测集：{suite}")
    name, agent_fn = SUITES[suite]
    report = run_suite(name, data.golden(name), agent_fn, save=True)
    summary = report.summary()
    summary["cases"] = report.table()
    return summary


def latest_eval(suite: str) -> dict[str, Any] | None:
    from agent_learning.evals import load_latest

    return load_latest(suite)


# ---------------------------------------------------------------------------
# 长任务
# ---------------------------------------------------------------------------

task_queue = DurableTaskQueue()


def _handle_task(task: dict[str, Any]) -> dict[str, Any]:
    kind = task["kind"]
    payload = task.get("payload") or {}
    if kind == "kb_reindex":
        from agent_learning import rag

        rag._INDEX_CACHE.clear()
        stats = kb_stats()
        return {"reindexed": True, **stats}
    if kind == "eval_run":
        return run_eval(payload.get("suite", "ecom_tasks"))
    return {"ok": True, "kind": kind}


def run_pending_tasks(limit: int = 5) -> list[dict[str, Any]]:
    return task_queue.run_worker(_handle_task, max_tasks=limit)
