import pytest
from app.workflows.leave import transition_leave
from app.workflows.approval import ApprovalService
from app.core.errors import DomainError

def test_leave_transition(): assert transition_leave("pending","approved") == "approved"
def test_leave_terminal_state():
    with pytest.raises(DomainError): transition_leave("approved","rejected")
def test_approval_decision():
    svc=ApprovalService(); item=svc.create("hr","send_offer",{"candidate":"C1"})
    assert svc.decide(item["approval_id"],"reviewer","approved")["status"] == "approved"
