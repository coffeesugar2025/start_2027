from datetime import date, datetime, timezone
from uuid import uuid4
from app.schemas import EmployeeCreate, LeaveCreate

class HRRepository:
    """Replaceable repository. In-memory implementation keeps local demo deterministic."""
    def __init__(self):
        self.employees: dict[str, dict] = {}
        self.leave_requests: dict[str, dict] = {}
        self.approvals: dict[str, dict] = {}
        self.seed()

    def seed(self):
        demo = [
            {"employee_id":"E1001","name":"Alex Chen","email":"alex@example.test","department":"Engineering","position":"Python Engineer","hire_date":date(2023,4,10),"status":"active"},
            {"employee_id":"E1002","name":"Jamie Wang","email":"jamie@example.test","department":"People Operations","position":"HR Specialist","hire_date":date(2022,8,1),"status":"active"},
            {"employee_id":"E1003","name":"Morgan Lee","email":"morgan@example.test","department":"Finance","position":"Analyst","hire_date":date(2024,1,15),"status":"active"},
        ]
        self.employees.update({e['employee_id']:e for e in demo})

    def list_employees(self): return list(self.employees.values())
    def get_employee(self, employee_id): return self.employees.get(employee_id)
    def create_employee(self, payload: EmployeeCreate):
        if payload.employee_id in self.employees: raise ValueError("employee_id already exists")
        data = payload.model_dump(); data["status"] = "active"
        self.employees[payload.employee_id] = data
        return data
    def create_leave(self, payload: LeaveCreate):
        if payload.employee_id not in self.employees: raise ValueError("employee not found")
        if payload.end_date < payload.start_date: raise ValueError("end_date must not precede start_date")
        rid = f"LV-{uuid4().hex[:10].upper()}"
        data = {"request_id":rid, **payload.model_dump(), "status":"pending", "created_at":datetime.now(timezone.utc)}
        self.leave_requests[rid] = data
        self.approvals[rid] = {"request_id":rid,"status":"pending","decision":None,"comment":""}
        return data
    def list_leaves(self): return list(self.leave_requests.values())
    def decide_leave(self, request_id, decision, comment=""):
        item = self.leave_requests.get(request_id)
        if not item: return None
        item["status"] = decision
        self.approvals[request_id] = {"request_id":request_id,"status":decision,"decision":decision,"comment":comment}
        return item

repository = HRRepository()
