from app.business.repository import repository
from app.core.errors import NotFoundError

class HRService:
    def employees(self): return repository.list_employees()
    def employee(self, employee_id):
        item = repository.get_employee(employee_id)
        if not item: raise NotFoundError("员工不存在")
        return item
    def create_employee(self, payload): return repository.create_employee(payload)
    def create_leave(self, payload): return repository.create_leave(payload)
    def leaves(self): return repository.list_leaves()
    def decide_leave(self, request_id, decision, comment):
        item = repository.decide_leave(request_id, decision, comment)
        if not item: raise NotFoundError("请假申请不存在")
        return item
hr_service = HRService()
