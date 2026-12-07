from app.domain.agent_schemas import AgentFinding, IncidentAnalysis, SupervisorPlan
from app.services.agent_runtime import create_supervisor_plan, run_specialist, synthesize_incident


def test_mock_supervisor_selects_specialists():
    plan = create_supervisor_plan("order-service", "Checkout requests are timing out")
    assert set(plan.selected_agents) == {"log", "database", "infrastructure"}
    assert len(plan.investigation_focus) >= 5


def test_mock_specialists_return_valid_structured_findings():
    for name in ("log", "database", "infrastructure"):
        finding = run_specialist(name, "order-service", "Checkout requests are timing out")
        assert isinstance(finding, AgentFinding)
        assert finding.agent == name
        assert 0 <= finding.confidence <= 1
        assert finding.observations


def test_mock_synthesis_requires_approval_and_uses_findings():
    findings = [run_specialist(name, "order-service", "Checkout timeout") .model_dump()
                for name in ("log", "database", "infrastructure")]
    sop = {"document_id": "SOP-DB-017", "title": "DB Pool Saturation"}
    analysis = synthesize_incident("order-service", "Checkout timeout", findings, sop)
    assert isinstance(analysis, IncidentAnalysis)
    assert analysis.severity == "high"
    assert analysis.remediation_requires_approval is True
    assert any("95%" in item for item in analysis.evidence)


def test_supervisor_plan_rejects_empty_agent_selection():
    try:
        SupervisorPlan(selected_agents=[], investigation_focus="No agents selected")
    except Exception:
        pass
    else:
        raise AssertionError("Empty agent selection must fail schema validation")
