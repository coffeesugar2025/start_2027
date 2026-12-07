from typing import TypedDict, Any
from app.agents.supervisor import supervisor

class HRGraphState(TypedDict, total=False):
    message: str
    context: dict[str, Any]
    route: str
    answer: str
    citations: list[dict]
    trace_id: str
    requires_approval: bool

def classify_node(state: HRGraphState):
    return {"route": supervisor.route(state["message"])}

def agent_node(state: HRGraphState):
    result,_=supervisor.run(state["message"],state.get("context"))
    return {"answer":result.answer,"citations":result.citations,"trace_id":result.trace_id,
            "requires_approval":result.requires_approval}

def build_hr_graph():
    try:
        from langgraph.graph import StateGraph, START, END
        graph=StateGraph(HRGraphState)
        graph.add_node("classify",classify_node)
        graph.add_node("agent",agent_node)
        graph.add_edge(START,"classify")
        graph.add_edge("classify","agent")
        graph.add_edge("agent",END)
        return graph.compile()
    except ImportError:
        return None

hr_graph=build_hr_graph()

def invoke_hr_graph(message: str, context: dict | None = None):
    state={"message":message,"context":context or {}}
    if hr_graph is not None:
        return hr_graph.invoke(state)
    result,key=supervisor.run(message,context)
    return {"route":key,"answer":result.answer,"citations":result.citations,
            "trace_id":result.trace_id,"requires_approval":result.requires_approval}
