from datetime import date
from app.business.repository import HRRepository
from app.schemas import LeaveCreate

def test_seed_employees_exist():
    repo=HRRepository(); assert len(repo.list_employees()) >= 3

def test_create_leave_pending():
    repo=HRRepository()
    item=repo.create_leave(LeaveCreate(employee_id="E1001",leave_type="annual",start_date=date(2026,12,20),end_date=date(2026,12,21),reason="Family event"))
    assert item["status"] == "pending"

def test_invalid_leave_dates():
    repo=HRRepository()
    try:
        repo.create_leave(LeaveCreate(employee_id="E1001",leave_type="annual",start_date=date(2026,12,22),end_date=date(2026,12,21),reason="Family event"))
    except ValueError as exc: assert "end_date" in str(exc)
    else: raise AssertionError("expected invalid date range")
