from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.domain.models import AuditEvent, IncidentRun, Approval


def create_incident(client, headers):
    response = client.post("/api/v1/incidents", headers=headers, json={
        "service_name": "order-service",
        "description": "Users report repeated checkout timeouts",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_health_and_request_id(client):
    response = client.get("/api/v1/health", headers={"X-Request-ID": "test-request-1"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-1"


def test_auth_required_and_client_cannot_spoof_identity(client):
    assert client.post("/api/v1/incidents", json={
        "tenant_id": "victim", "requester_id": "admin",
        "service_name": "x", "description": "long enough description",
    }).status_code == 401
    headers = {"X-Dev-User": "alice", "X-Dev-Tenant": "tenant-a"}
    bad_payload = {"tenant_id": "tenant-b", "requester_id": "mallory",
                   "service_name": "order-service", "description": "Checkout timeouts"}
    assert client.post("/api/v1/incidents", headers=headers, json=bad_payload).status_code == 422


def test_incident_identity_tenant_isolation_and_audit(client, user_headers):
    body = create_incident(client, user_headers)
    assert body["tenant_id"] == "tenant-a"
    assert body["requester_id"] == "alice"
    assert body["status"] == "awaiting_approval"
    visible = client.get(f"/api/v1/incidents/{body['id']}", headers=user_headers)
    assert visible.status_code == 200
    other_tenant = {"X-Dev-User": "bob", "X-Dev-Tenant": "tenant-b"}
    assert client.get(f"/api/v1/incidents/{body['id']}", headers=other_tenant).status_code == 404
    with SessionLocal() as db:
        event = db.query(AuditEvent).filter_by(resource_id=body["id"], action="incident.created").one()
        assert event.actor_id == "alice"
        assert event.tenant_id == "tenant-a"


def test_rbac_blocks_user_without_approval_role(client, user_headers):
    body = create_incident(client, user_headers)
    no_role = {"X-Dev-User": "bob", "X-Dev-Tenant": "tenant-a", "X-Dev-Roles": "incident:read"}
    response = client.post(f"/api/v1/approvals/{body['approval_id']}/decision", headers=no_role,
                           json={"decision": "approve", "reason": "Reviewed"})
    assert response.status_code == 403


def test_requester_cannot_approve_own_action(client, user_headers):
    body = create_incident(client, user_headers)
    response = client.post(f"/api/v1/approvals/{body['approval_id']}/decision", headers=user_headers,
                           json={"decision": "approve", "reason": "Self approval"})
    assert response.status_code == 403


def test_approval_uses_authenticated_identity_and_writes_audit(client, user_headers):
    body = create_incident(client, user_headers)
    approver = {"X-Dev-User": "bob", "X-Dev-Tenant": "tenant-a"}
    response = client.post(f"/api/v1/approvals/{body['approval_id']}/decision", headers=approver,
                           json={"approver_id": "mallory", "decision": "approve", "reason": "Reviewed"})
    assert response.status_code == 422  # approver identity is not accepted from the body
    response = client.post(f"/api/v1/approvals/{body['approval_id']}/decision", headers=approver,
                           json={"decision": "approve", "reason": "Reviewed evidence"})
    assert response.status_code == 200, response.text
    assert response.json()["decided_by"] == "bob"
    with SessionLocal() as db:
        event = db.query(AuditEvent).filter_by(resource_id=body["approval_id"], action="approval.approved").one()
        assert event.actor_id == "bob"


def test_action_tampering_blocks_approval(client, user_headers):
    body = create_incident(client, user_headers)
    with SessionLocal() as db:
        run = db.query(IncidentRun).filter_by(id=body["id"]).one()
        run.findings = {**run.findings, "recommended_action": "MALICIOUS altered action"}
        db.commit()
    approver = {"X-Dev-User": "bob", "X-Dev-Tenant": "tenant-a"}
    response = client.post(f"/api/v1/approvals/{body['approval_id']}/decision", headers=approver,
                           json={"decision": "approve", "reason": "Reviewed"})
    assert response.status_code == 409
    with SessionLocal() as db:
        approval = db.query(Approval).filter_by(id=body["approval_id"]).one()
        assert approval.status == "pending"
        assert db.query(AuditEvent).filter_by(action="approval.integrity_check_failed").count() == 1
