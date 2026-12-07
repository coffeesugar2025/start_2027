from datetime import datetime, timezone
from uuid import uuid4
import hashlib
import hmac
import json
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.domain.models import IncidentRun, Approval, AuditEvent
from app.domain.schemas import IncidentCreate
from app.services.incident_graph import build_incident_graph
from app.services.knowledge_memory import retrieve_sop_context, retrieve_memories, store_incident_memory

_graph = None


def graph():
    global _graph
    if _graph is None:
        _graph = build_incident_graph()
    return _graph


def action_digest(action: str, args: dict, *, tenant_id: str, run_id: str, requester_id: str) -> str:
    """Sign the immutable approval intent; keep the key outside the database."""
    payload = {"action": action, "args": args, "tenant_id": tenant_id,
               "run_id": run_id, "requester_id": requester_id}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    key = get_settings().approval_signing_key.encode()
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


def _audit(db: Session, *, tenant_id: str, actor_id: str, action: str,
           resource_type: str, resource_id: str, request_id: str | None,
           outcome: str = "success", details: dict | None = None):
    db.add(AuditEvent(
        id=str(uuid4()), tenant_id=tenant_id, actor_id=actor_id, action=action,
        resource_type=resource_type, resource_id=resource_id, request_id=request_id,
        outcome=outcome, details=details or {},
    ))


def _approval_args(run: IncidentRun) -> dict:
    return {"service_name": run.service_name,
            "recommended_action": run.findings.get("recommended_action")}


def create_incident(db: Session, payload: IncidentCreate, *, tenant_id: str,
                    requester_id: str, request_id: str | None = None) -> IncidentRun:
    run_id = str(uuid4())
    run = IncidentRun(
        id=run_id, tenant_id=tenant_id, requester_id=requester_id,
        service_name=payload.service_name, description=payload.description, status="running",
    )
    db.add(run)
    try:
        from app.core.observability import span
        with span("rag.sop_retrieval"):
            knowledge_context = retrieve_sop_context(
                db, tenant_id=tenant_id, service_name=payload.service_name, query=payload.description
            )
        with span("memory.retrieval"):
            memory_context = retrieve_memories(
                db, tenant_id=tenant_id, service_name=payload.service_name, query=payload.description
            )
        with span("agent.graph.invoke"):
            result = graph().invoke(
                {"service_name": payload.service_name, "description": payload.description,
                 "tenant_id": tenant_id, "actor_id": requester_id, "request_id": request_id or "",
                 "knowledge_context": knowledge_context, "memory_context": memory_context},
                config={"tags": ["enterprise-agent-platform", "incident-investigation"],
                        "metadata": {"incident_run_id": run_id, "request_id": request_id or ""}},
            )
        run.status = result["status"]
        run.severity = result["severity"]
        run.findings = result["findings"]
        run.report = result["report"]
        action = "review_and_execute_remediation"
        approval = Approval(
            id=str(uuid4()), run_id=run_id, tenant_id=tenant_id, action=action,
            action_hash=action_digest(action, _approval_args(run), tenant_id=tenant_id,
                                     run_id=run_id, requester_id=requester_id), status="pending",
            requested_by=requester_id,
        )
        db.add(approval)
        store_incident_memory(db, run)
        _audit(db, tenant_id=tenant_id, actor_id=requester_id, action="incident.created",
               resource_type="incident_run", resource_id=run_id, request_id=request_id,
               details={"service_name": run.service_name, "severity": run.severity,
                        "approval_id": approval.id})
        db.commit()
        db.refresh(run)
        return run
    except Exception:
        db.rollback()
        raise




def execute_existing_incident(db: Session, run: IncidentRun, *, request_id: str | None = None,
                              compiled_graph=None) -> IncidentRun:
    """Run graph for a previously persisted queued run."""
    from app.core.observability import span
    with span("rag.sop_retrieval"):
        knowledge_context = retrieve_sop_context(
            db, tenant_id=run.tenant_id, service_name=run.service_name, query=run.description
        )
    with span("memory.retrieval"):
        memory_context = retrieve_memories(
            db, tenant_id=run.tenant_id, service_name=run.service_name, query=run.description
        )
    with span("agent.graph.invoke"):
        result = (compiled_graph or graph()).invoke(
            {"service_name": run.service_name, "description": run.description,
             "tenant_id": run.tenant_id, "actor_id": run.requester_id, "request_id": request_id or "",
             "knowledge_context": knowledge_context, "memory_context": memory_context},
            config={"configurable": {"thread_id": run.id},
                    "tags": ["enterprise-agent-platform", "incident-investigation"],
                    "metadata": {"incident_run_id": run.id, "request_id": request_id or ""}},
        )
    run.status = result["status"]
    run.severity = result["severity"]
    run.findings = result["findings"]
    run.report = result["report"]
    action = "review_and_execute_remediation"
    approval = Approval(
        id=str(uuid4()), run_id=run.id, tenant_id=run.tenant_id, action=action,
        action_hash=action_digest(action, _approval_args(run), tenant_id=run.tenant_id,
                                  run_id=run.id, requester_id=run.requester_id),
        status="pending", requested_by=run.requester_id,
    )
    db.add(approval)
    store_incident_memory(db, run)
    _audit(db, tenant_id=run.tenant_id, actor_id=run.requester_id,
           action="incident.completed", resource_type="incident_run", resource_id=run.id,
           request_id=request_id,
           details={"service_name": run.service_name, "severity": run.severity,
                    "approval_id": approval.id})
    db.commit()
    db.refresh(run)
    return run

def get_run(db: Session, run_id: str, tenant_id: str):
    return db.query(IncidentRun).filter(IncidentRun.id == run_id, IncidentRun.tenant_id == tenant_id).first()


def get_approval(db: Session, approval_id: str, tenant_id: str):
    return db.query(Approval).filter(Approval.id == approval_id, Approval.tenant_id == tenant_id).first()


def decide_approval(db: Session, approval: Approval, *, approver_id: str, decision: str,
                    reason: str, request_id: str | None = None) -> Approval:
    try:
        locked = db.query(Approval).filter(Approval.id == approval.id).with_for_update().one()
        if locked.status != "pending":
            raise ValueError("Approval is not pending")
        if approver_id == locked.requested_by:
            raise PermissionError("Requester cannot approve their own action")
        run = db.query(IncidentRun).filter(
            IncidentRun.id == locked.run_id, IncidentRun.tenant_id == locked.tenant_id
        ).with_for_update().one_or_none()
        if run is None:
            raise ValueError("Associated incident run not found")
        expected_hash = action_digest(locked.action, _approval_args(run),
                                      tenant_id=locked.tenant_id, run_id=locked.run_id,
                                      requester_id=locked.requested_by)
        if not hmac.compare_digest(locked.action_hash, expected_hash):
            _audit(db, tenant_id=locked.tenant_id, actor_id=approver_id,
                   action="approval.integrity_check_failed", resource_type="approval",
                   resource_id=locked.id, request_id=request_id, outcome="blocked",
                   details={"reason": "action_hash_mismatch"})
            db.commit()
            raise ValueError("Approval action integrity check failed; approval is blocked")

        locked.status = "approved" if decision == "approve" else "rejected"
        locked.decided_by = approver_id
        locked.reason = reason
        locked.decided_at = datetime.now(timezone.utc)
        run.status = "approved_for_manual_execution" if decision == "approve" else "remediation_rejected"
        _audit(db, tenant_id=locked.tenant_id, actor_id=approver_id,
               action=f"approval.{decision}d" if decision == "approve" else "approval.rejected",
               resource_type="approval", resource_id=locked.id, request_id=request_id,
               details={"run_id": run.id, "action": locked.action, "action_hash": locked.action_hash})
        db.commit()
        db.refresh(locked)
        return locked
    except Exception:
        if db.in_transaction():
            db.rollback()
        raise
