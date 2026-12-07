from datetime import datetime
from typing import Literal, Any
from pydantic import BaseModel, Field, ConfigDict


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=5, max_length=4000)


class AsyncIncidentCreate(IncidentCreate):
    priority: int = Field(default=0, ge=-10, le=10)
    token_budget: int | None = Field(default=None, ge=100, le=1000000)


class IncidentResponse(BaseModel):
    id: str
    tenant_id: str
    requester_id: str
    service_name: str
    description: str
    status: str
    severity: str
    findings: dict[str, Any]
    report: str | None
    approval_id: str | None = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=3, max_length=1000)


class ApprovalResponse(BaseModel):
    id: str
    run_id: str
    action: str
    status: str
    requested_by: str
    decided_by: str | None
    reason: str | None
    model_config = ConfigDict(from_attributes=True)
