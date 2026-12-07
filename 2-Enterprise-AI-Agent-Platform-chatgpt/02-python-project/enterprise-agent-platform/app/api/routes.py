from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import get_settings
from app.core.security import Principal, get_current_principal, require_roles
from app.domain.schemas import IncidentCreate, AsyncIncidentCreate, IncidentResponse, ApprovalDecision, ApprovalResponse
from app.services.incident_service import create_incident, get_run, get_approval, decide_approval
from app.services.agent_runtime import AgentConfigurationError, AgentExecutionError
from app.domain.knowledge_schemas import KnowledgeDocumentCreate, KnowledgeSearchRequest
from app.domain.models import AuditEvent
from app.services.knowledge_memory import ingest_document, search_knowledge, retrieve_memories
from uuid import uuid4
import hashlib
import json
from datetime import datetime, timezone
from app.domain.models import AgentTask, IncidentRun
from app.domain.runtime_schemas import TaskAccepted, TaskStatus
from app.domain.business_schemas import InventoryUpsert, InventoryResponse, OrderCreate, OrderResponse, OutboxResponse
from app.domain.models import InventoryItem, SalesOrder, IntegrationOutbox
from app.services.business_integration import (upsert_inventory, create_order, list_outbox,
    mark_outbox_published, InsufficientInventory, UnknownSKU)

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]


@router.get("/health")
def health():
    return {"status": "ok", "service": "enterprise-agent-platform"}


@router.post("/incidents", response_model=IncidentResponse, status_code=201)
def submit_incident(payload: IncidentCreate, request: Request, db: DB,
                    principal: Annotated[Principal, Depends(require_roles("incident:create"))]):
    try:
        return create_incident(db, payload, tenant_id=principal.tenant_id,
                               requester_id=principal.subject, request_id=request.state.request_id)
    except AgentConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AgentExecutionError as exc:
        raise HTTPException(status_code=502, detail="Agent investigation failed; no remediation was executed") from exc




@router.post("/incidents/async", response_model=TaskAccepted, status_code=202)
def submit_incident_async(payload: AsyncIncidentCreate, request: Request, db: DB,
        principal: Annotated[Principal, Depends(require_roles("incident:create"))],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None):
    if not idempotency_key or len(idempotency_key) > 200:
        raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required")
    request_hash = hashlib.sha256(json.dumps(
        payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()
    existing = db.query(AgentTask).filter(
        AgentTask.tenant_id == principal.tenant_id,
        AgentTask.idempotency_key == idempotency_key,
    ).one_or_none()
    if existing:
        if existing.request_hash != request_hash:
            raise HTTPException(status_code=409, detail="Idempotency-Key was already used with a different request")
        return TaskAccepted(task_id=existing.id, run_id=existing.run_id,
                            status=existing.status, priority=existing.priority,
                            token_budget=existing.token_budget, created_at=existing.created_at)
    run_id, task_id = str(uuid4()), str(uuid4())
    from app.core.observability import make_traceparent
    incoming_traceparent = make_traceparent()
    run = IncidentRun(
        id=run_id, tenant_id=principal.tenant_id, requester_id=principal.subject,
        service_name=payload.service_name, description=payload.description, status="queued",
    )
    task = AgentTask(
        id=task_id, run_id=run_id, tenant_id=principal.tenant_id,
        idempotency_key=idempotency_key, request_hash=request_hash, status="queued",
        request_id=request.state.request_id, traceparent=incoming_traceparent,
        priority=payload.priority,
        token_budget=payload.token_budget or get_settings().agent_task_token_budget,
    )
    db.add_all([run, task])
    db.add(AuditEvent(
        id=str(uuid4()), tenant_id=principal.tenant_id, actor_id=principal.subject,
        action="agent_task.queued", resource_type="agent_task", resource_id=task_id,
        request_id=request.state.request_id, outcome="success",
        details={"run_id": run_id, "service_name": payload.service_name,
                 "priority": payload.priority,
                 "token_budget": task.token_budget},
    ))
    try:
        db.commit()
    except Exception:
        db.rollback()
        existing = db.query(AgentTask).filter(
            AgentTask.tenant_id == principal.tenant_id,
            AgentTask.idempotency_key == idempotency_key,
        ).one_or_none()
        if existing is None:
            raise
        if existing.request_hash != request_hash:
            raise HTTPException(status_code=409, detail="Idempotency-Key was already used with a different request")
        task = existing
    db.refresh(task)
    return TaskAccepted(task_id=task.id, run_id=task.run_id,
                        status=task.status, priority=task.priority,
                        token_budget=task.token_budget, created_at=task.created_at)


@router.get("/tasks/{task_id}", response_model=TaskStatus)
def read_task(task_id: str, db: DB,
        principal: Annotated[Principal, Depends(require_roles("incident:read"))]):
    task = db.query(AgentTask).filter(
        AgentTask.id == task_id, AgentTask.tenant_id == principal.tenant_id
    ).one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/tasks/{task_id}/cancel", response_model=TaskStatus)
def cancel_task(task_id: str, db: DB, request: Request,
        principal: Annotated[Principal, Depends(require_roles("incident:create"))]):
    task = db.query(AgentTask).filter(
        AgentTask.id == task_id, AgentTask.tenant_id == principal.tenant_id
    ).with_for_update().one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status in {"succeeded", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Task is already terminal")
    task.cancel_requested = True
    if task.status == "queued":
        task.status = "cancelled"
        run = db.query(IncidentRun).filter(IncidentRun.id == task.run_id).one()
        run.status = "cancelled"
    db.add(AuditEvent(
        id=str(uuid4()), tenant_id=principal.tenant_id, actor_id=principal.subject,
        action="agent_task.cancel_requested", resource_type="agent_task", resource_id=task.id,
        request_id=request.state.request_id, outcome="success", details={"status": task.status},
    ))
    db.commit()
    db.refresh(task)
    return task


@router.get("/incidents/{run_id}", response_model=IncidentResponse)
def read_incident(run_id: str, db: DB,
                  principal: Annotated[Principal, Depends(require_roles("incident:read"))]):
    run = get_run(db, run_id, principal.tenant_id)
    if not run:
        raise HTTPException(status_code=404, detail="Incident run not found")
    return run


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalResponse)
def submit_approval_decision(approval_id: str, payload: ApprovalDecision, request: Request, db: DB,
        principal: Annotated[Principal, Depends(require_roles("approval:decide"))]):
    approval = get_approval(db, approval_id, principal.tenant_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    try:
        return decide_approval(db, approval, approver_id=principal.subject,
                               decision=payload.decision, reason=payload.reason,
                               request_id=request.state.request_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/knowledge/documents", status_code=201)
def create_knowledge_document(payload: KnowledgeDocumentCreate, request: Request, db: DB,
        principal: Annotated[Principal, Depends(require_roles("knowledge:write"))]):
    try:
        result = ingest_document(
            db, tenant_id=principal.tenant_id, service_name=payload.service_name,
            title=payload.title, content=payload.content, source_uri=payload.source_uri,
        )
        db.add(AuditEvent(
            id=str(uuid4()), tenant_id=principal.tenant_id, actor_id=principal.subject,
            action="knowledge.document_ingested", resource_type="knowledge_document",
            resource_id=result["document_id"], request_id=request.state.request_id,
            outcome="success", details={"title": payload.title, "chunks_created": result["chunks_created"]},
        ))
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Knowledge embedding service failed") from exc


@router.post("/knowledge/search")
def knowledge_search(payload: KnowledgeSearchRequest, db: DB,
        principal: Annotated[Principal, Depends(require_roles("knowledge:read"))]):
    try:
        hits = search_knowledge(db, tenant_id=principal.tenant_id,
                                service_name=payload.service_name, query=payload.query,
                                limit=payload.limit)
        return {"results": hits, "count": len(hits)}
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="Knowledge retrieval failed") from exc


@router.post("/memory/search")
def memory_search(payload: KnowledgeSearchRequest, db: DB,
        principal: Annotated[Principal, Depends(require_roles("incident:read"))]):
    memories = retrieve_memories(db, tenant_id=principal.tenant_id,
                                 service_name=payload.service_name, query=payload.query,
                                 limit=payload.limit)
    return {"results": memories, "count": len(memories)}


@router.put("/business/inventory", response_model=InventoryResponse)
def business_upsert_inventory(payload: InventoryUpsert, db: DB,
        principal: Annotated[Principal, Depends(require_roles("business:inventory:write"))]):
    try:
        item = upsert_inventory(db, principal.tenant_id, payload.sku, payload.name, payload.available_quantity)
        return item
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/business/inventory", response_model=list[InventoryResponse])
def business_list_inventory(db: DB,
        principal: Annotated[Principal, Depends(require_roles("business:inventory:read"))]):
    return db.query(InventoryItem).filter_by(tenant_id=principal.tenant_id).order_by(InventoryItem.sku).all()


@router.post("/business/orders", response_model=OrderResponse, status_code=201)
def business_create_order(payload: OrderCreate, request: Request, db: DB,
        principal: Annotated[Principal, Depends(require_roles("business:order:create"))],
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None):
    if not idempotency_key or len(idempotency_key) > 200:
        raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required")
    try:
        order, created = create_order(db, tenant_id=principal.tenant_id, idempotency_key=idempotency_key,
            customer_ref=payload.customer_ref, sku=payload.sku, quantity=payload.quantity)
        db.add(AuditEvent(id=str(uuid4()), tenant_id=principal.tenant_id, actor_id=principal.subject,
            action="business.order.created" if created else "business.order.idempotent_replay",
            resource_type="sales_order", resource_id=order.id, request_id=request.state.request_id,
            outcome="success", details={"sku": order.sku, "quantity": order.quantity}))
        db.commit(); db.refresh(order)
        return order
    except UnknownSKU as exc:
        db.rollback(); raise HTTPException(status_code=404, detail="SKU not found") from exc
    except InsufficientInventory as exc:
        db.rollback(); raise HTTPException(status_code=409, detail="Insufficient inventory") from exc
    except ValueError as exc:
        db.rollback(); raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/business/orders", response_model=list[OrderResponse])
def business_list_orders(db: DB,
        principal: Annotated[Principal, Depends(require_roles("business:order:read"))]):
    return db.query(SalesOrder).filter_by(tenant_id=principal.tenant_id).order_by(SalesOrder.created_at.desc()).limit(100).all()


@router.get("/business/outbox", response_model=list[OutboxResponse])
def business_list_outbox(db: DB,
        principal: Annotated[Principal, Depends(require_roles("business:integration:read"))]):
    return list_outbox(db, principal.tenant_id)


@router.post("/business/outbox/{event_id}/ack", response_model=OutboxResponse)
def business_ack_outbox(event_id: str, db: DB,
        principal: Annotated[Principal, Depends(require_roles("business:integration:admin"))]):
    event = mark_outbox_published(db, event_id, principal.tenant_id)
    if event is None: raise HTTPException(status_code=404, detail="Outbox event not found")
    return event
