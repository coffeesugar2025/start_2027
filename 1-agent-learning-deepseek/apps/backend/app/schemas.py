"""API 数据模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateSessionRequest(BaseModel):
    scenario: str = Field(default="ecom", pattern="^(ecom|ops)$")
    title: str | None = None


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=4000)


class ApprovalRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject|edit)$")
    note: str = ""
    args: dict[str, Any] | None = None


class TaskRequest(BaseModel):
    kind: str = Field(default="kb_reindex")
    payload: dict[str, Any] = Field(default_factory=dict)


class EvalRequest(BaseModel):
    suite: str = Field(default="ecom_tasks")


class SessionOut(BaseModel):
    session_id: str
    thread_id: str
    scenario: str
    title: str
    status: str
    created_at: str
    updated_at: str
    run_id: str | None = None


class MessageOut(BaseModel):
    role: str
    content: str
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    tool_name: str | None = None
    at: str = ""


class SessionDetail(SessionOut):
    messages: list[MessageOut] = Field(default_factory=list)
    pending_approval: dict[str, Any] | None = None
