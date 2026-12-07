"""Real LangGraph smoke test; runs in CI when LangGraph is installed."""
import sys
import pytest

if getattr(sys.modules.get("langgraph"), "__file__", None) is None:
    pytest.skip("LangGraph is not installed in this environment", allow_module_level=True)

from app.services.incident_graph import build_incident_graph


def test_real_langgraph_compiles_and_runs_mock_investigation():
    result = build_incident_graph().invoke({
        "service_name": "order-service",
        "description": "Checkout requests are timing out due to database connection timeouts",
    })
    assert result["status"] == "awaiting_approval"
    assert result["severity"] == "high"
    assert result["findings"]["remediation_requires_approval"] is True
    assert len(result["findings"]["agent_findings"]) == 3
