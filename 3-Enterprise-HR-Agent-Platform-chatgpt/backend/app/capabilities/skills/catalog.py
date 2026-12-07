SKILLS = {
 "recruitment_planning": {"name":"招聘计划设计","description":"基于岗位需求生成招聘计划；不得自动作出录用决定。","instructions":"输出岗位画像、招聘渠道、面试环节、风险与人工决策点。"},
 "employee_service": {"name":"员工服务","description":"回答员工政策问题并指出需要 HR 核实的内容。","instructions":"优先检索已批准制度；证据不足时明确说明，不猜测政策。"},
 "leave_assistance": {"name":"假勤辅助","description":"解释假期规则、整理申请信息。","instructions":"提交申请前确认日期和理由；审批由授权主管完成。"},
 "onboarding": {"name":"入职协调","description":"拆分入职任务并跟踪进度。","instructions":"任务分派和外部通知需要权限检查与必要审批。"},
}

def list_skills(): return [{"id":k, **v} for k,v in SKILLS.items()]
