from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.domain.models import KnowledgeChunk, IncidentMemory
from app.services.knowledge_memory import ingest_document, search_knowledge, retrieve_memories
from app.services.mcp_gateway import ToolContext, ToolAccessDenied, gateway


def test_knowledge_ingestion_and_tenant_isolated_retrieval(client):
    with SessionLocal() as db:
        result = ingest_document(
            db, tenant_id="tenant-a", service_name="order-service",
            title="Checkout timeout SOP",
            content=("When checkout requests time out, inspect database connection pool saturation "
                     "and query latency. Validate pool wait time and slow query samples before changes."),
            source_uri="kb://sop/checkout",
        )
        db.commit()
        assert result["chunks_created"] == 1
        own = search_knowledge(db, tenant_id="tenant-a", service_name="order-service",
                               query="database connection pool timeout")
        other = search_knowledge(db, tenant_id="tenant-b", service_name="order-service",
                                 query="database connection pool timeout")
        assert own and own[0]["document_id"] == result["document_id"]
        assert other == []


def test_knowledge_api_requires_role_and_uses_authenticated_tenant(client):
    no_role = {"X-Dev-User": "alice", "X-Dev-Tenant": "tenant-a", "X-Dev-Roles": "incident:read"}
    payload = {"title": "Database SOP", "service_name": "order-service",
               "content": "Inspect connection pool wait time and slow query latency carefully."}
    assert client.post("/api/v1/knowledge/documents", headers=no_role, json=payload).status_code == 403
    writer = {"X-Dev-User": "alice", "X-Dev-Tenant": "tenant-a", "X-Dev-Roles": "knowledge:write,knowledge:read"}
    created = client.post("/api/v1/knowledge/documents", headers=writer, json=payload)
    assert created.status_code == 201, created.text
    search = client.post("/api/v1/knowledge/search", headers=writer,
                         json={"service_name": "order-service", "query": "connection pool"})
    assert search.status_code == 200
    assert search.json()["count"] == 1
    other = {"X-Dev-User": "bob", "X-Dev-Tenant": "tenant-b", "X-Dev-Roles": "knowledge:read"}
    isolated = client.post("/api/v1/knowledge/search", headers=other,
                           json={"service_name": "order-service", "query": "connection pool"})
    assert isolated.json()["count"] == 0


def test_incident_memory_persisted_and_tenant_scoped(client, user_headers):
    created = client.post("/api/v1/incidents", headers=user_headers, json={
        "service_name": "order-service", "description": "Checkout requests time out due to database pool pressure"
    })
    assert created.status_code == 201, created.text
    with SessionLocal() as db:
        memory = db.query(IncidentMemory).filter_by(run_id=created.json()["id"]).one()
        assert memory.tenant_id == "tenant-a"
        own = retrieve_memories(db, tenant_id="tenant-a", service_name="order-service",
                                query="checkout database pool timeouts")
        other = retrieve_memories(db, tenant_id="tenant-b", service_name="order-service",
                                  query="checkout database pool timeouts")
        assert own
        assert other == []


def test_mcp_gateway_enforces_agent_tool_allowlist_and_context():
    context = ToolContext(tenant_id="tenant-a", actor_id="alice", service_name="order-service")
    result = gateway.invoke(agent="log", tool_name="read_service_logs", context=context,
                            arguments={"tenant_id": "tenant-b", "service_name": "victim"})
    assert result["service"] == "order-service"
    try:
        gateway.invoke(agent="log", tool_name="read_database_metrics", context=context)
    except ToolAccessDenied:
        pass
    else:
        raise AssertionError("Log Agent must not access DB tools")
    try:
        gateway.invoke_mcp_tool(tool_name="delete_production_data", context=context)
    except ToolAccessDenied:
        pass
    else:
        raise AssertionError("Unknown and write tools must be denied")
