from app.core.security import Principal,Role,require_roles,can_view_employee
from app.core.errors import PermissionDeniedError
from app.security.guardrails import requires_human_review,redact_for_logs

def test_role_guard():
    try: require_roles(Principal("u","t",frozenset({Role.EMPLOYEE})),Role.HR)
    except PermissionDeniedError: return
    raise AssertionError("expected permission error")
def test_manager_department_scope():
    p=Principal("m","t",frozenset({Role.MANAGER}),"eng")
    assert can_view_employee(p,"e1","eng") and not can_view_employee(p,"e2","sales")
def test_sensitive_actions_require_review(): assert requires_human_review("hire")
def test_redaction(): assert "[REDACTED_EMAIL]" in redact_for_logs("mail a@b.com")
