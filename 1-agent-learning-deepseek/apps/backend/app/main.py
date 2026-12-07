"""FastAPI 入口：把 Agent 平台暴露成 HTTP / SSE 接口。"""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from agent_learning import data
from agent_learning.config import settings
from apps.backend.app import services
from apps.backend.app.core import SCENARIO_PERMISSION, User, resolve_user, store
from apps.backend.app.graphs import graph_mermaid
from apps.backend.app.schemas import (
    ApprovalRequest,
    ChatRequest,
    CreateSessionRequest,
    EvalRequest,
    TaskRequest,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    data.ensure_db()
    stop = threading.Event()

    def worker() -> None:
        while not stop.is_set():
            try:
                services.run_pending_tasks(3)
            except Exception:  # noqa: BLE001
                pass
            stop.wait(1.0)

    thread = threading.Thread(target=worker, daemon=True, name="task-worker")
    thread.start()
    yield
    stop.set()


app = FastAPI(title="Agent Platform", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_user(x_user_id: str = Header(default="U-1001")) -> User:
    user = resolve_user(x_user_id)
    if user is None:
        raise HTTPException(status_code=401, detail=f"未知用户 {x_user_id}")
    return user


def require(user: User, permission: str) -> None:
    if not user.can(permission):
        raise HTTPException(status_code=403, detail=f"角色 {user.role} 缺少权限 {permission}")


def _session_or_404(session_id: str, user: User) -> dict[str, Any]:
    session = store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    if session["user_id"] != user.user_id and user.role not in {"ops_admin", "auditor"}:
        if not (user.can("approval:act") and session.get("pending_approval")):
            raise HTTPException(status_code=403, detail="无权访问该会话")
    return session


# ---------------------------------------------------------------------------
# 基础
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mode": "offline" if settings.offline else "online",
        "provider": settings.provider,
        "versions": {
            "langchain": version("langchain"),
            "langgraph": version("langgraph"),
            "deepagents": version("deepagents"),
        },
        "time": services.now(),
    }


@app.get("/api/me")
def me(user: User = Depends(get_user)) -> dict[str, Any]:
    return {
        "user_id": user.user_id,
        "name": user.name,
        "role": user.role,
        "tenant": user.tenant,
        "permissions": sorted(user.permissions),
    }


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------


@app.post("/api/sessions")
def create_session(body: CreateSessionRequest, user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, SCENARIO_PERMISSION[body.scenario])
    session = store.create_session(body.scenario, body.title, user.user_id)
    return {k: session[k] for k in ("session_id", "thread_id", "scenario", "title", "status", "created_at", "updated_at")}


@app.get("/api/sessions")
def list_sessions(user: User = Depends(get_user)) -> list[dict[str, Any]]:
    return [
        {
            "session_id": s["session_id"],
            "title": s["title"],
            "scenario": s["scenario"],
            "status": s["status"],
            "updated_at": s["updated_at"],
        }
        for s in store.list_sessions(user.user_id if user.role not in {"ops_admin", "auditor"} else None)
    ]


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str, user: User = Depends(get_user)) -> dict[str, Any]:
    session = _session_or_404(session_id, user)
    return {
        **{k: session[k] for k in ("session_id", "thread_id", "scenario", "title", "status", "created_at", "updated_at")},
        "run_id": session.get("run_id"),
        "messages": session["messages"],
        "pending_approval": session["pending_approval"],
    }


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, user: User = Depends(get_user)) -> dict[str, Any]:
    _session_or_404(session_id, user)
    return {"deleted": store.delete_session(session_id)}


# ---------------------------------------------------------------------------
# 对话（SSE）
# ---------------------------------------------------------------------------


def _sse_response(generator) -> StreamingResponse:
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.post("/api/chat")
def chat(body: ChatRequest, user: User = Depends(get_user)) -> StreamingResponse:
    session = _session_or_404(body.session_id, user)
    require(user, SCENARIO_PERMISSION[session["scenario"]])
    return _sse_response(services.run_turn(body.session_id, body.message, user))


@app.post("/api/approvals/{approval_id}")
def approve(approval_id: str, body: ApprovalRequest, user: User = Depends(get_user)) -> StreamingResponse:
    require(user, "approval:act")
    approval = store.get_approval(approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="审批单不存在")
    session = store.get_session(approval["session_id"])
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require(user, SCENARIO_PERMISSION[session["scenario"]])
    return _sse_response(
        services.resume_turn(approval_id, body.decision, body.note, body.args, user)
    )


# ---------------------------------------------------------------------------
# 可观测
# ---------------------------------------------------------------------------


@app.get("/api/trace/{run_id}")
def get_trace(run_id: str, user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "trace:read")
    trace = store.get_trace(run_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace 不存在")
    spans = []
    raw_spans = trace.get("spans", [])
    base = min((span.get("start", 0) for span in raw_spans), default=0)
    for span in raw_spans:
        spans.append(
            {
                "id": span["span_id"],
                "parent_id": span.get("parent_id"),
                "name": span["name"],
                "kind": span["kind"],
                "start_ms": round((span.get("start", base) - base) * 1000, 2),
                "duration_ms": span.get("duration_ms", 0),
                "attributes": span.get("attributes", {}),
                "error": span.get("error"),
            }
        )
    return {
        "run_id": run_id,
        "summary": {
            "spans": len(spans),
            "duration_ms": round(sum(s["duration_ms"] for s in spans), 2),
            "errors": [s["name"] for s in spans if s["error"]],
        },
        "spans": spans,
    }


@app.get("/api/graph/{scenario}")
def graph_info(scenario: str, user: User = Depends(get_user)) -> dict[str, Any]:
    if scenario not in {"ecom", "ops"}:
        raise HTTPException(status_code=404, detail="未知场景")
    require(user, SCENARIO_PERMISSION[scenario])
    return {"scenario": scenario, "mermaid": graph_mermaid(scenario)}


# ---------------------------------------------------------------------------
# 评测
# ---------------------------------------------------------------------------


@app.get("/api/eval/suites")
def eval_suites(user: User = Depends(get_user)) -> list[dict[str, Any]]:
    require(user, "eval:read")
    return [
        {"name": "ecom_tasks", "cases": len(data.golden("ecom_tasks"))},
        {"name": "ops_tasks", "cases": len(data.golden("ops_tasks"))},
        {"name": "tool_calls", "cases": len(data.golden("tool_calls"))},
    ]


@app.post("/api/eval/run")
def eval_run(body: EvalRequest, user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "eval:run")
    try:
        return services.run_eval(body.suite)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/eval/latest")
def eval_latest(suite: str = Query(default="ecom_tasks"), user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "eval:read")
    payload = services.latest_eval(suite)
    if payload is None:
        raise HTTPException(status_code=404, detail="暂无评测结果，请先运行")
    summary = payload["summary"]
    summary["cases"] = [
        {
            "case_id": r["case_id"],
            "passed": r["passed"],
            "score": r["score"],
            "ms": r["latency_ms"],
            "tokens": r["tokens"],
            "tools": r["tools_called"],
            "failures": r["failures"],
        }
        for r in payload["results"]
    ]
    return summary


# ---------------------------------------------------------------------------
# 知识库
# ---------------------------------------------------------------------------


@app.get("/api/kb/search")
def kb_search(q: str = Query(min_length=1), k: int = Query(default=4, ge=1, le=10), user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "kb:read")
    return services.kb_search(q, k)


@app.get("/api/kb/docs")
def kb_docs(user: User = Depends(get_user)) -> list[dict[str, Any]]:
    require(user, "kb:read")
    return services.kb_docs()


@app.get("/api/kb/stats")
def kb_stats(user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "kb:read")
    return services.kb_stats()


# ---------------------------------------------------------------------------
# 运维
# ---------------------------------------------------------------------------


@app.get("/api/ops/alerts")
def ops_alerts(user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "chat:ops")
    alerts = data.ops()["alerts"]
    return {"count": len(alerts), "alerts": alerts}


@app.get("/api/ops/services")
def ops_services(user: User = Depends(get_user)) -> list[dict[str, Any]]:
    require(user, "chat:ops")
    return data.ops()["services"]


# ---------------------------------------------------------------------------
# 长任务
# ---------------------------------------------------------------------------


@app.post("/api/tasks")
def create_task(body: TaskRequest, user: User = Depends(get_user)) -> dict[str, Any]:
    require(user, "task:write")
    task_id = services.task_queue.enqueue(body.kind, body.payload)
    return {"task_id": task_id, "kind": body.kind}


@app.get("/api/tasks")
def list_tasks(user: User = Depends(get_user)) -> dict[str, Any]:
    rows = services.task_queue._conn.execute(
        "SELECT task_id, kind, status, attempts, result FROM async_tasks ORDER BY created_at DESC LIMIT 20"
    ).fetchall()
    items = [
        {
            "task_id": row["task_id"],
            "kind": row["kind"],
            "status": row["status"],
            "attempts": row["attempts"],
            "result": (row["result"] or "")[:400],
        }
        for row in rows
    ]
    return {"stats": services.task_queue.stats(), "items": items}
