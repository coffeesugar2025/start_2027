import os
import sys
import tempfile
import types
import importlib.util
import pytest
from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["APP_ENV"] = "test"
os.environ["AGENT_MODE"] = "mock"
os.environ["OIDC_ISSUER"] = ""
os.environ["OIDC_AUDIENCE"] = ""
os.environ["OIDC_JWKS_URL"] = ""

# The build container used for this source bundle does not include LangGraph.
# This deterministic test double validates API/service wiring only; it is NOT
# a substitute for the real LangGraph integration test run in CI/deployment.
if importlib.util.find_spec("langgraph") is None and "langgraph" not in sys.modules:
    graph_module = types.ModuleType("langgraph.graph")
    class _CompiledGraph:
        def invoke(self, state, config=None):
            return {
                "status": "awaiting_approval", "severity": "high",
                "findings": {
                    "root_cause_hypothesis": "Database connection pool saturation",
                    "evidence": ["Log error count: 42", "DB connection pool usage: 95%"],
                    "sop": "SOP-DB-017",
                    "recommended_action": "Review connection pool configuration and query latency",
                    "remediation_requires_approval": True,
                },
                "report": "Mock incident report",
            }
    class StateGraph:
        def __init__(self, state_type): pass
        def add_node(self, *args, **kwargs): pass
        def add_edge(self, *args, **kwargs): pass
        def compile(self, checkpointer=None): return _CompiledGraph()
    graph_module.StateGraph = StateGraph
    graph_module.START = "__start__"
    graph_module.END = "__end__"
    package = types.ModuleType("langgraph")
    package.graph = graph_module
    sys.modules["langgraph"] = package
    sys.modules["langgraph.graph"] = graph_module

from app.core.config import get_settings
get_settings.cache_clear()
from app.core.database import engine, Base
from app.main import app

@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client

@pytest.fixture()
def user_headers():
    return {"X-Dev-User": "alice", "X-Dev-Tenant": "tenant-a"}
