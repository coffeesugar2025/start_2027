from app.business.repository import repository
from app.capabilities.tools.registry import registry, ToolSpec

def employee_lookup(employee_id: str):
    employee = repository.get_employee(employee_id)
    return employee or {"error":"employee_not_found"}

def leave_policy(leave_type: str):
    policies = {"annual":"年假按公司制度及当地法律执行；具体余额以 HRIS 为准。",
                "sick":"病假需按制度提交证明材料；具体要求由 HR 确认。",
                "personal":"事假需提前申请并经授权主管审批。"}
    return {"leave_type":leave_type,"policy":policies.get(leave_type,"请联系 HR 核实该假种规则。")}

for spec in [
    ToolSpec("employee_lookup","按员工编号查询演示员工资料",employee_lookup),
    ToolSpec("leave_policy_lookup","查询假期制度说明",leave_policy),
    ToolSpec("send_offer","向候选人发送录用通知（需要人工审批）",lambda **kw:{"queued":True},True,("hr","hr_admin")),
]:
    try: registry.register(spec)
    except ValueError: pass
