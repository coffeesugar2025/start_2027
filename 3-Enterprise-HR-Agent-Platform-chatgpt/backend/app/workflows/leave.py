from enum import StrEnum
from app.core.errors import DomainError

class LeaveStatus(StrEnum):
    PENDING="pending"
    APPROVED="approved"
    REJECTED="rejected"

ALLOWED={LeaveStatus.PENDING:{LeaveStatus.APPROVED,LeaveStatus.REJECTED},LeaveStatus.APPROVED:set(),LeaveStatus.REJECTED:set()}
def transition_leave(current: str, target: str) -> str:
    try: c,t=LeaveStatus(current),LeaveStatus(target)
    except ValueError as exc: raise DomainError("无效的请假状态") from exc
    if t not in ALLOWED[c]: raise DomainError(f"不允许从 {c} 转换到 {t}")
    return t.value
