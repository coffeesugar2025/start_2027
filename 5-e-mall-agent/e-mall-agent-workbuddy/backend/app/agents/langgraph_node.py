from typing import Any

from langchain_core.messages import AIMessage, ToolMessage

from app.agents.tools import local_tools

from app.domain.models import User
from app.observability.tracer import TraceCollector
from app.rag import get_rag_pipeline
from app.security.rbac import filter_tools
from .agent_model import SupervisorState, PERSONA
from ..context.engine import ContextEngine
from ..observability.tracer import current_trace_id


class ContextNode:
    def __init__(self, user, tracer, engine):
        self.user = user
        self.tracer = tracer
        self.engine = engine

    def __call__(self, state: SupervisorState) -> dict[str, Any]:
        # 这里就是节点逻辑
        print("context_node start -----------")
        current_user = User(id=state["user_id"], name=self.user.name, role=state["role"])
        docs = get_rag_pipeline().retrieve(state["user_input"])
        catalog = filter_tools(local_tools(), current_user)
        messages, snapshot = self.engine.build(
            persona=PERSONA, user=current_user, retrieved_docs=docs,
            tools=catalog, history=state.get("history", []), user_input=state["user_input"],
        )
        self.tracer.record(state["trace_id"], "context", "context_built", snapshot.as_dict())
        print("context_node end -----------")
        return {"messages": messages, "context_snapshot": snapshot.as_dict()}



class RouteNode:
    def __init__(self, tracer):
        self.tracer = tracer
    def __call__(self, state: SupervisorState) -> dict[str, Any]:
        print("route_node start -----------")
        from app.agents.supervisor import classify_route
        route = classify_route(state["user_input"])
        print("route is :", route)
        self.tracer.record(state["trace_id"], "route", "intent", {"route": route})
        print("route_node end -----------")
        return {"route": route}


class FinalizeNode:
    def __init__(self, tracer):
        self.tracer = tracer
    def __call__(self, state: SupervisorState) -> dict[str, Any]:
        print("finalize_node start -----------")
        answer = ""
        for message in reversed(state.get("messages", [])):
            if isinstance(message, AIMessage) and message.content and not message.tool_calls:
                answer = str(message.content)
                break
        answer = answer or "已处理完成，但未能生成具体内容。"
        self.tracer.record(state["trace_id"], "finalize", "answer", {"length": len(answer)})
        print("finalize_node end -----------")
        return {"final_answer": answer}

