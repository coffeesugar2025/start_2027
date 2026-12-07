from dataclasses import dataclass
from enum import StrEnum
from app.core.errors import PermissionDeniedError

class Role(StrEnum):
    EMPLOYEE = "employee"
    MANAGER = "manager"
    HR = "hr"
    HR_ADMIN = "hr_admin"
    SYSTEM_ADMIN = "system_admin"

@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str
    roles: frozenset[Role]
    department_id: str | None = None

    def has_any_role(self, *roles: Role) -> bool:
        return bool(self.roles.intersection(roles))

def require_roles(principal: Principal, *roles: Role) -> None:
    if not principal.has_any_role(*roles):
        raise PermissionDeniedError("当前用户无权执行此操作")

def can_view_employee(principal: Principal, employee_id: str, employee_department: str) -> bool:
    if principal.has_any_role(Role.HR_ADMIN, Role.SYSTEM_ADMIN, Role.HR):
        return True
    if principal.user_id == employee_id:
        return True
    return principal.has_any_role(Role.MANAGER) and principal.department_id == employee_department
