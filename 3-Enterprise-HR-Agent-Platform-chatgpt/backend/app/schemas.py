from datetime import date, datetime
from typing import Any
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None

class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    agent: str
    requires_approval: bool = False
    trace_id: str

class EmployeeCreate(BaseModel):
    employee_id: str
    name: str
    email: str
    department: str
    position: str
    hire_date: date

class EmployeeOut(EmployeeCreate):
    status: str = "active"

class LeaveCreate(BaseModel):
    employee_id: str
    leave_type: str
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=1000)

class LeaveOut(BaseModel):
    request_id: str
    employee_id: str
    leave_type: str
    start_date: date
    end_date: date
    reason: str
    status: str
    created_at: datetime

class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    comment: str = ""

class AgentTaskOut(BaseModel):
    task_id: str
    status: str
    result: dict[str, Any] = {}
