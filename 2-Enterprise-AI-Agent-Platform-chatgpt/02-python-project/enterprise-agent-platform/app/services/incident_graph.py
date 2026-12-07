"""Supervisor-led multi-agent incident investigation graph."""
from typing import TypedDict, Any

from langgraph.graph import StateGraph, START, END

from app.domain.agent_schemas import AgentFinding
from app.services.agent_runtime import (
    create_supervisor_plan, run_specialist, synthesize_incident,
)
from app.services.tools import search_sop
from app.services.runtime_governance import check_task_deadline


class IncidentState(TypedDict, total=False):
    service_name: str
    description: str
    selected_agents: list[str]
    investigation_focus: str
    log_finding: dict[str, Any]
    db_finding: dict[str, Any]
    infra_finding: dict[str, Any]
    sop: dict[str, Any]
    severity: str
    findings: dict[str, Any]
    report: str
    status: str
    tenant_id: str
    actor_id: str
    request_id: str
    knowledge_context: dict[str, Any]
    memory_context: list[dict[str, Any]]


def supervisor(state: IncidentState):
    check_task_deadline()
    plan = create_supervisor_plan(state["service_name"], state["description"])
    return {"selected_agents": plan.selected_agents,
            "investigation_focus": plan.investigation_focus}


def specialist_node(agent_name: str, output_key: str):
    def node(state: IncidentState):
        check_task_deadline()
        if agent_name not in state.get("selected_agents", []):
            return {output_key: None}
        finding = run_specialist(agent_name, state["service_name"], state["description"],
                                 tenant_id=state.get("tenant_id", ""),
                                 actor_id=state.get("actor_id", "agent-runtime"),
                                 request_id=state.get("request_id"))
        return {output_key: finding.model_dump(mode="json")}
    return node


def retrieve_sop(state: IncidentState):
    check_task_deadline()
    # Context is retrieved by the service layer with the authenticated tenant scope.
    return {"sop": state.get("knowledge_context") or search_sop(state["service_name"])}


def synthesize(state: IncidentState):
    check_task_deadline()
    findings = [state[key] for key in ("log_finding", "db_finding", "infra_finding")
                if state.get(key)]
    analysis = synthesize_incident(
        state["service_name"], state["description"], findings, state["sop"],
        state.get("memory_context", []),
    )
    return {
        "severity": analysis.severity,
        "findings": {
            "root_cause_hypothesis": analysis.root_cause_hypothesis,
            "evidence": analysis.evidence,
            "sop": state["sop"]["document_id"],
            "knowledge_citations": state["sop"].get("citations", []),
            "historical_memories": state.get("memory_context", []),
            "recommended_action": analysis.recommended_action,
            "confidence": analysis.confidence,
            "remediation_requires_approval": True,
            "agent_plan": {
                "selected_agents": state.get("selected_agents", []),
                "investigation_focus": state.get("investigation_focus", ""),
            },
            "agent_findings": findings,
        },
    }


def build_report(state: IncidentState):
    check_task_deadline()
    findings = state["findings"]
    report = (
        f"Incident investigation for {state['service_name']}\n"
        f"Severity: {state['severity']}\n"
        f"Likely cause: {findings['root_cause_hypothesis']}\n"
        f"Confidence: {findings.get('confidence', 0):.0%}\n"
        f"Evidence: {'; '.join(findings['evidence'])}\n"
        f"SOP: {findings['sop']}\n"
        f"Recommendation: {findings['recommended_action']}\n"
        "No production remediation was executed by this investigation workflow."
    )
    return {"report": report, "status": "awaiting_approval"}


def build_incident_graph(checkpointer=None):
    graph = StateGraph(IncidentState)
    graph.add_node("supervisor", supervisor)
    graph.add_node("log_agent", specialist_node("log", "log_finding"))
    graph.add_node("db_agent", specialist_node("database", "db_finding"))
    graph.add_node("infra_agent", specialist_node("infrastructure", "infra_finding"))
    graph.add_node("retrieve_sop", retrieve_sop)
    graph.add_node("synthesize", synthesize)
    graph.add_node("build_report", build_report)

    graph.add_edge(START, "supervisor")
    # Supervisor chooses the specialists; selected specialists and SOP retrieval run in parallel.
    graph.add_edge("supervisor", "log_agent")
    graph.add_edge("supervisor", "db_agent")
    graph.add_edge("supervisor", "infra_agent")
    graph.add_edge("supervisor", "retrieve_sop")
    graph.add_edge(["log_agent", "db_agent", "infra_agent", "retrieve_sop"], "synthesize")
    graph.add_edge("synthesize", "build_report")
    graph.add_edge("build_report", END)
    return graph.compile(checkpointer=checkpointer)
