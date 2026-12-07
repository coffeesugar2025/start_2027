from datetime import datetime
from pydantic import BaseModel, ConfigDict


class TaskAccepted(BaseModel):
    task_id: str
    run_id: str
    status: str
    priority: int = 0
    token_budget: int = 20000
    created_at: datetime


class TaskStatus(BaseModel):
    id: str
    run_id: str
    status: str
    attempts: int
    priority: int = 0
    token_budget: int = 20000
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float | None = None
    cancel_requested: bool
    last_error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
