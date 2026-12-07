from app.agents.supervisor import supervisor
from app.orchestration.graph import invoke_hr_graph

def test_supervisor_routes_recruitment(): assert supervisor.route("请帮我写一个 Python 工程师招聘 JD") == "recruitment"
def test_supervisor_routes_leave(): assert supervisor.route("我想申请年假") == "attendance"
def test_graph_returns_answer():
    result=invoke_hr_graph("公司的年假政策是什么？")
    assert result["answer"] and result["route"] == "attendance"


def test_supervisor_routes_onboarding(): assert supervisor.route("请给新员工安排入职") == "onboarding"
def test_supervisor_routes_analytics(): assert supervisor.route("分析部门人员统计") == "analytics"
