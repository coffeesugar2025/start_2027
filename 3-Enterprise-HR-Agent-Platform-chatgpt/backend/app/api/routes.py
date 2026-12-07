from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_principal
from app.schemas import ChatRequest, ChatResponse, EmployeeCreate, LeaveCreate, ApprovalDecision
from app.business.services import hr_service
from app.core.security import Principal, Role, require_roles
from app.core.errors import DomainError, NotFoundError
from app.knowledge.retrieval import knowledge_base
from app.orchestration.graph import invoke_hr_graph
from app.memory.service import memory_service
from app.audit.service import audit_service
from app.observability.tracing import trace_store
from app.capabilities.mcp.gateway import mcp_gateway
from app.capabilities.skills.catalog import list_skills
from app.workflows.approval import approval_service

router=APIRouter()

@router.get("/dashboard")
def dashboard(principal: Principal=Depends(get_principal)):
    return {"employees":len(hr_service.employees()),"pending_leaves":sum(1 for x in hr_service.leaves() if x["status"]=="pending"),
            "agent_runs":len(trace_store.list()),"knowledge_documents":len(knowledge_base.documents)}

@router.get("/employees")
def employees(principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    return hr_service.employees()

@router.post("/employees")
def create_employee(payload: EmployeeCreate, principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN)
    try: result=hr_service.create_employee(payload)
    except ValueError as exc: raise HTTPException(409,str(exc)) from exc
    audit_service.record(principal.user_id,"employee.create",payload.employee_id,"success")
    return result

@router.get("/leaves")
def leaves(principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    return hr_service.leaves()

@router.post("/leaves")
def create_leave(payload: LeaveCreate, principal: Principal=Depends(get_principal)):
    if principal.user_id != payload.employee_id and not principal.has_any_role(Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN):
        raise HTTPException(403,"只能为本人提交请假申请")
    try: result=hr_service.create_leave(payload)
    except ValueError as exc: raise HTTPException(400,str(exc)) from exc
    audit_service.record(principal.user_id,"leave.create",result["request_id"],"success")
    return result

@router.post("/leaves/{request_id}/decision")
def decide_leave(request_id: str, payload: ApprovalDecision, principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.MANAGER,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN)
    try: result=hr_service.decide_leave(request_id,payload.decision,payload.comment)
    except NotFoundError as exc: raise HTTPException(404,str(exc)) from exc
    audit_service.record(principal.user_id,"leave.decision",request_id,payload.decision)
    return result

@router.post("/chat",response_model=ChatResponse)
def chat(payload: ChatRequest, principal: Principal=Depends(get_principal)):
    cid=payload.conversation_id or str(uuid4())
    memory_service.add_message(cid,"user",payload.message)
    result=invoke_hr_graph(payload.message,{"user_id":principal.user_id,"tenant_id":principal.tenant_id})
    memory_service.add_message(cid,"assistant",result["answer"])
    trace=trace_store.record(result.get("route","supervisor"),"completed",metadata={"tenant_id":principal.tenant_id})
    audit_service.record(principal.user_id,"agent.chat",cid,"success",{"route":result.get("route")})
    return ChatResponse(conversation_id=cid,answer=result["answer"],agent=result.get("route","employee"),
                        requires_approval=result.get("requires_approval",False),trace_id=trace["trace_id"])


@router.post("/recruitment/plan")
def recruitment_plan(payload: dict, principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    title=str(payload.get("job_title", "未指定岗位"))
    result=invoke_hr_graph(f"请制定 {title} 的招聘计划", {"tenant_id":principal.tenant_id})
    audit_service.record(principal.user_id,"recruitment.plan",title,"drafted")
    return {"job_title":title,"draft":result["answer"],"citations":result.get("citations",[]),"human_decision_required":True}

@router.post("/onboarding/checklist")
def onboarding_checklist(payload: dict, principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    name=str(payload.get("employee_name", "新员工"))
    result=invoke_hr_graph(f"为 {name} 制定新员工入职任务清单", {"tenant_id":principal.tenant_id})
    return {"employee_name":name,"checklist":result["answer"],"requires_human_confirmation":True}

@router.post("/learning/plan")
def learning_plan(payload: dict, principal: Principal=Depends(get_principal)):
    goal=str(payload.get("goal", "提升岗位能力"))
    result=invoke_hr_graph(f"请制定培训学习计划：{goal}", {"tenant_id":principal.tenant_id})
    return {"goal":goal,"plan":result["answer"]}

@router.post("/performance/prepare")
def performance_prepare(payload: dict, principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    result=invoke_hr_graph("请协助整理绩效目标和工作事实，不要给出绩效等级", {"tenant_id":principal.tenant_id})
    return {"preparation":result["answer"],"final_rating_by_ai":False}

@router.get("/knowledge/search")
def search_knowledge(q: str, principal: Principal=Depends(get_principal)):
    return {"results":knowledge_base.search(q)}

@router.get("/agents")
def agents(principal: Principal=Depends(get_principal)):
    return [{"id":k,"name":v.agent_name,"status":"available"} for k,v in __import__("app.agents.supervisor",fromlist=["supervisor"]).supervisor.agents.items()]

@router.get("/mcp/servers")
def mcp_servers(principal: Principal=Depends(get_principal)): return mcp_gateway.list_servers()
@router.get("/mcp/tools")
def mcp_tools(principal: Principal=Depends(get_principal)): return mcp_gateway.list_tools()
@router.get("/skills")
def skills(principal: Principal=Depends(get_principal)): return list_skills()

@router.get("/approvals")
def approvals(principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    return list(approval_service.requests.values())

@router.post("/approvals/{approval_id}/decision")
def decide_approval(approval_id: str,payload: ApprovalDecision,principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN,Role.MANAGER)
    try: item=approval_service.decide(approval_id,principal.user_id,payload.decision,payload.comment)
    except ValueError as exc: raise HTTPException(409,str(exc)) from exc
    if not item: raise HTTPException(404,"审批不存在")
    audit_service.record(principal.user_id,"approval.decision",approval_id,payload.decision)
    return item

@router.get("/audit")
def audit(principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR_ADMIN,Role.SYSTEM_ADMIN)
    return audit_service.list_events()

@router.get("/observability/traces")
def traces(principal: Principal=Depends(get_principal)):
    require_roles(principal,Role.HR,Role.HR_ADMIN,Role.SYSTEM_ADMIN)
    return trace_store.list()
