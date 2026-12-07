"""Durable database-backed worker for long-running incident investigations."""
from __future__ import annotations

import argparse
import logging
import os
import socket
import time
import threading
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.domain.models import AgentTask, IncidentRun, AuditEvent, RuntimeCoordinator
from app.services.incident_graph import build_incident_graph
from app.services.incident_service import execute_existing_incident

logger = logging.getLogger("enterprise_agent.worker")


def _utcnow():
    return datetime.now(timezone.utc)


def _lease_is_valid(expires_at: datetime | None) -> bool:
    if expires_at is None:
        return False
    # SQLite drops timezone metadata for DateTime columns; interpret stored values as UTC.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > _utcnow()


def _claim_one(
    db: Session, worker_id: str, lease_seconds: int, max_attempts: int = 3,
    max_concurrent_tasks: int = 8, max_concurrent_tasks_per_tenant: int = 3,
):
    """Claim one task atomically and terminalize expired tasks that cannot be retried."""
    now = _utcnow()
    # A singleton coordinator row serializes claim decisions across workers. The
    # task claim is committed while this lock is held, so later claimers see the
    # newly-running task before evaluating global and tenant concurrency caps.
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as dialect_insert
        db.execute(dialect_insert(RuntimeCoordinator).values(id=1).on_conflict_do_nothing())
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as dialect_insert
        db.execute(dialect_insert(RuntimeCoordinator).values(id=1).on_conflict_do_nothing())
    elif db.query(RuntimeCoordinator).filter(RuntimeCoordinator.id == 1).one_or_none() is None:
        db.add(RuntimeCoordinator(id=1))
        db.flush()
    coordinator = db.query(RuntimeCoordinator).filter(
        RuntimeCoordinator.id == 1
    ).with_for_update().one()
    coordinator.updated_at = now
    # A process may disappear without running its exception/finally handlers. Reconcile
    # expired leases here so cancelled or exhausted tasks cannot remain `running` forever.
    expired = (db.query(AgentTask)
        .filter(
            AgentTask.status == "running",
            AgentTask.lease_expires_at < now,
            or_(
                AgentTask.cancel_requested.is_(True),
                AgentTask.attempts >= AgentTask.max_attempts,
                AgentTask.attempts >= max_attempts,
            ),
        )
        .with_for_update(skip_locked=True)
        .all())
    for stale in expired:
        cap = min(stale.max_attempts, max_attempts)
        if stale.cancel_requested or stale.attempts >= cap:
            terminal_status = "cancelled" if stale.cancel_requested else "failed"
            stale.status = terminal_status
            stale.worker_id = None
            stale.lease_expires_at = None
            if terminal_status == "failed":
                stale.last_error_code = stale.last_error_code or "WorkerLeaseExpired"
                stale.last_error = stale.last_error or (
                    "Worker lease expired and retry budget was exhausted"
                )
            run = db.query(IncidentRun).filter(IncidentRun.id == stale.run_id).one_or_none()
            if run:
                run.status = terminal_status
            db.add(AuditEvent(
                id=str(uuid4()), tenant_id=stale.tenant_id, actor_id=worker_id,
                action=f"agent_task.{terminal_status}", resource_type="agent_task",
                resource_id=stale.id,
                outcome="success" if terminal_status == "cancelled" else "failure",
                details={"reason": "expired_lease", "attempts": stale.attempts},
            ))
    if expired:
        db.flush()
    active_global = db.query(AgentTask).filter(
        AgentTask.status == "running", AgentTask.lease_expires_at > now
    ).count()
    if active_global >= max_concurrent_tasks:
        db.commit()
        return None

    query = (db.query(AgentTask)
             .filter(
                 or_(
                     ((AgentTask.status == "queued") &
                      ((AgentTask.next_attempt_at.is_(None)) | (AgentTask.next_attempt_at <= now))),
                     ((AgentTask.status == "running") & (AgentTask.lease_expires_at < now)),
                 ),
                 AgentTask.cancel_requested.is_(False),
             )
             .order_by(AgentTask.priority.desc(), AgentTask.created_at.asc())
             .with_for_update(skip_locked=True))
    excluded_tenants: set[str] = set()
    task = None
    while True:
        candidate_query = query
        if excluded_tenants:
            candidate_query = candidate_query.filter(~AgentTask.tenant_id.in_(excluded_tenants))
        candidate = candidate_query.first()
        if candidate is None:
            break
        tenant_active = db.query(AgentTask).filter(
            AgentTask.tenant_id == candidate.tenant_id,
            AgentTask.status == "running",
            AgentTask.lease_expires_at > now,
        ).count()
        if tenant_active >= max_concurrent_tasks_per_tenant:
            excluded_tenants.add(candidate.tenant_id)
            continue
        task = candidate
        break
    if task is None:
        if expired:
            db.commit()
        else:
            db.rollback()
        return None
    previous_status = task.status
    previous_worker_id = task.worker_id
    previous_generation = task.lease_generation
    task.status = "running"
    task.worker_id = worker_id
    task.lease_expires_at = now + timedelta(seconds=lease_seconds)
    task.attempts += 1
    task.started_at = task.started_at or now
    task.finished_at = None
    task.lease_generation += 1
    generation = task.lease_generation
    if previous_status == "running":
        db.add(AuditEvent(
            id=str(uuid4()), tenant_id=task.tenant_id, actor_id=worker_id,
            action="agent_task.lease_reclaimed", resource_type="agent_task",
            resource_id=task.id, outcome="success",
            details={"previous_worker_id": previous_worker_id,
                     "previous_generation": previous_generation,
                     "new_generation": generation},
        ))
    run = db.query(IncidentRun).filter(IncidentRun.id == task.run_id).one()
    if run.status in {"queued", "failed"}:
        run.status = "running"
    db.commit()
    return task.id, task.run_id, task.attempts, task.max_attempts, generation, task.token_budget


def _heartbeat(task_id: str, worker_id: str, generation: int, lease_seconds: int, stop: threading.Event):
    interval = max(5, lease_seconds // 3)
    while not stop.wait(interval):
        with SessionLocal() as db:
            task = db.query(AgentTask).filter(
                AgentTask.id == task_id, AgentTask.worker_id == worker_id,
                AgentTask.lease_generation == generation, AgentTask.status == "running",
                AgentTask.lease_expires_at > _utcnow(),
            ).one_or_none()
            if task is None:
                return
            task.lease_expires_at = _utcnow() + timedelta(seconds=lease_seconds)
            db.commit()


def _chaos_pause_after_claim() -> None:
    """Test-only pause used to SIGKILL a real worker after its DB claim commits."""
    settings = get_settings()
    if settings.app_env != "test" or os.getenv("RUNTIME_CHAOS_TEST_MODE") != "true":
        return
    ready_file = os.getenv("RUNTIME_CHAOS_READY_FILE")
    release_file = os.getenv("RUNTIME_CHAOS_RELEASE_FILE")
    if not ready_file or not release_file:
        raise RuntimeError(
            "Chaos test mode requires RUNTIME_CHAOS_READY_FILE and RUNTIME_CHAOS_RELEASE_FILE"
        )
    ready = Path(ready_file)
    ready.parent.mkdir(parents=True, exist_ok=True)
    ready.write_text(f"pid={os.getpid()}\n", encoding="utf-8")
    deadline = time.monotonic() + float(os.getenv("RUNTIME_CHAOS_WAIT_SECONDS", "120"))
    release = Path(release_file)
    while not release.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("Timed out waiting for chaos test release file")
        time.sleep(0.05)


def _task_cancelled(task_id: str) -> bool:
    with SessionLocal() as db:
        task = db.query(AgentTask).filter(AgentTask.id == task_id).one_or_none()
        return task is None or task.cancel_requested


def _finish(task_id: str, *, worker_id: str, generation: int, status: str, error: Exception | None = None):
    with SessionLocal() as db:
        task = db.query(AgentTask).filter(AgentTask.id == task_id).with_for_update().one_or_none()
        if (task is None or task.worker_id != worker_id
                or task.lease_generation != generation
                or not _lease_is_valid(task.lease_expires_at)):
            # A stale or expired worker must never commit after its lease has been superseded.
            db.rollback()
            return
        actor_id = task.worker_id
        task.status = status
        task.worker_id = None
        task.lease_expires_at = None
        task.last_error_code = type(error).__name__ if error else None
        task.last_error = str(error)[:2000] if error else None
        run = db.query(IncidentRun).filter(IncidentRun.id == task.run_id).one_or_none()
        if run and status in {"cancelled", "failed"}:
            run.status = status
        if status in {"succeeded", "failed", "cancelled"}:
            task.finished_at = _utcnow()
        db.add(AuditEvent(
            id=str(uuid4()), tenant_id=task.tenant_id, actor_id=actor_id or "runtime-worker",
            action=f"agent_task.{status}", resource_type="agent_task", resource_id=task.id,
            outcome="success" if status in {"succeeded", "cancelled"} else "failure",
            details={"attempts": task.attempts, "error_type": type(error).__name__ if error else None},
        ))
        db.commit()
        from app.core.observability import METRICS
        METRICS.inc("agent_tasks_finished_total", labels={"outcome": status})


def _postgres_checkpoint_url(database_url: str) -> str | None:
    if not database_url.startswith("postgresql"):
        return None
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def _persist_usage(task_id: str, run_id: str, record) -> None:
    """Persist each provider usage callback immediately, including failed tasks."""
    from app.domain.models import AgentUsageRecord
    with SessionLocal() as db:
        task = db.query(AgentTask).filter(AgentTask.id == task_id).one_or_none()
        if task is None:
            return
        db.add(AgentUsageRecord(
            id=str(uuid4()), task_id=task_id, run_id=run_id, tenant_id=task.tenant_id,
            provider=record.provider, model=record.model,
            input_tokens=record.input_tokens, output_tokens=record.output_tokens,
            total_tokens=record.total_tokens, estimated_cost_usd=record.estimated_cost_usd,
        ))
        task.input_tokens += record.input_tokens
        task.output_tokens += record.output_tokens
        task.total_tokens += record.total_tokens
        if record.estimated_cost_usd is not None:
            task.estimated_cost_usd = (task.estimated_cost_usd or 0.0) + record.estimated_cost_usd
        db.commit()
    from app.core.observability import METRICS
    METRICS.inc("agent_llm_input_tokens_total", record.input_tokens,
                labels={"provider": record.provider})
    METRICS.inc("agent_llm_output_tokens_total", record.output_tokens,
                labels={"provider": record.provider})
    if record.estimated_cost_usd is not None:
        METRICS.inc("agent_llm_estimated_cost_usd_total", record.estimated_cost_usd,
                    labels={"provider": record.provider})


def run_once(worker_id: str | None = None) -> bool:
    settings = get_settings()
    from app.core.observability import configure_otel
    configure_otel(enabled=settings.otel_enabled, service_name=settings.observability_service_name,
                   endpoint=settings.otel_exporter_otlp_endpoint, sample_ratio=settings.otel_sample_ratio)
    worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}"
    with SessionLocal() as db:
        claimed = _claim_one(
            db, worker_id, settings.worker_lease_seconds, settings.worker_max_attempts,
            settings.runtime_max_concurrent_tasks,
            settings.runtime_max_concurrent_tasks_per_tenant,
        )
    if not claimed:
        return False
    task_id, run_id, attempt, max_attempts, generation, token_budget = claimed
    with SessionLocal() as db:
        envelope = db.query(AgentTask).filter(AgentTask.id == task_id).one()
        request_id, traceparent = envelope.request_id, envelope.traceparent

    _chaos_pause_after_claim()

    if _task_cancelled(task_id):
        _finish(task_id, worker_id=worker_id, generation=generation, status="cancelled")
        return True

    heartbeat_stop = threading.Event()
    heartbeat = threading.Thread(
        target=_heartbeat,
        args=(task_id, worker_id, generation, settings.worker_lease_seconds, heartbeat_stop),
        daemon=True,
    )
    heartbeat.start()
    try:
        from app.services.runtime_governance import UsageTracker, runtime_execution_context
        tracker = UsageTracker(
            token_budget=token_budget,
            max_output_tokens=min(settings.agent_max_output_tokens, max(64, token_budget // 3)),
            model=settings.openai_model,
            input_cost_per_1k=settings.openai_input_cost_per_1k_usd,
            output_cost_per_1k=settings.openai_output_cost_per_1k_usd,
            persist=lambda record: _persist_usage(task_id, run_id, record),
        )
        already_completed = False
        with SessionLocal() as db:
            run = db.query(IncidentRun).filter(IncidentRun.id == run_id).one()
            already_completed = run.status in {
                "awaiting_approval", "approved_for_manual_execution", "remediation_rejected"
            }
            if not already_completed:
                checkpoint_url = settings.checkpoint_database_url or settings.database_url
                pg_url = _postgres_checkpoint_url(checkpoint_url)
                if pg_url:
                    # PostgresSaver owns a connection pool for this execution only.
                    from langgraph.checkpoint.postgres import PostgresSaver
                    with PostgresSaver.from_conn_string(pg_url) as saver:
                        saver.setup()
                        compiled = build_incident_graph(checkpointer=saver)
                        from app.core.observability import bind_context, span
                        with bind_context(request_id=request_id, traceparent=traceparent, task_id=task_id, run_id=run_id):
                            with span("worker.agent_task"):
                                with runtime_execution_context(settings.runtime_task_timeout_seconds, tracker):
                                    execute_existing_incident(db, run, request_id=request_id, compiled_graph=compiled)
                else:
                    # SQLite is a local-dev fallback; durable business state remains in SQL,
                    # but LangGraph checkpoints require PostgreSQL.
                    logger.warning("SQLite worker mode: LangGraph checkpoint persistence is disabled")
                    compiled = build_incident_graph()
                    from app.core.observability import bind_context, span
                    with bind_context(request_id=request_id, traceparent=traceparent, task_id=task_id, run_id=run_id):
                        with span("worker.agent_task"):
                            with runtime_execution_context(settings.runtime_task_timeout_seconds, tracker):
                                execute_existing_incident(db, run, request_id=request_id, compiled_graph=compiled)
        if already_completed:
            # The business transaction may have committed before a worker crash.
            # Do not replay a completed graph and duplicate approvals/memory rows.
            _finish(task_id, worker_id=worker_id, generation=generation, status="succeeded")
            return True
        if _task_cancelled(task_id):
            _finish(task_id, worker_id=worker_id, generation=generation, status="cancelled")
        else:
            _finish(task_id, worker_id=worker_id, generation=generation, status="succeeded")
    except Exception as exc:
        from app.services.runtime_governance import TokenBudgetExceeded
        logger.exception("Agent task execution failed", extra={"task_id": task_id, "run_id": run_id})
        if _task_cancelled(task_id):
            _finish(task_id, worker_id=worker_id, generation=generation, status="cancelled", error=exc)
        elif isinstance(exc, TokenBudgetExceeded):
            _finish(task_id, worker_id=worker_id, generation=generation, status="failed", error=exc)
        elif attempt < min(max_attempts, settings.worker_max_attempts):
            with SessionLocal() as db:
                task = db.query(AgentTask).filter(
                    AgentTask.id == task_id, AgentTask.worker_id == worker_id,
                    AgentTask.lease_generation == generation,
                    AgentTask.lease_expires_at > _utcnow(),
                ).one_or_none()
                if task is None:
                    return True
                task.next_attempt_at = _utcnow() + timedelta(seconds=min(60, 2 ** attempt))
                task.status = "queued"
                task.worker_id = None
                task.lease_expires_at = None
                task.last_error_code = type(exc).__name__
                task.last_error = str(exc)[:2000]
                db.commit()
        else:
            _finish(task_id, worker_id=worker_id, generation=generation, status="failed", error=exc)
            with SessionLocal() as db:
                task = db.query(AgentTask).filter(AgentTask.id == task_id).one_or_none()
                run = db.query(IncidentRun).filter(IncidentRun.id == run_id).one_or_none()
                if task and task.status == "failed" and run:
                    run.status = "failed"
                    db.commit()
    finally:
        heartbeat_stop.set()
        heartbeat.join(timeout=2)
    return True


def serve_forever():
    settings = get_settings()
    logger.info("Starting Agent Runtime worker")
    while True:
        did_work = run_once()
        if not did_work:
            time.sleep(settings.worker_poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Enterprise Agent Runtime worker")
    parser.add_argument("--once", action="store_true", help="claim and execute at most one task")
    parser.add_argument("--worker-id", default=None, help="stable worker identity for diagnostics")
    args = parser.parse_args()
    if args.once:
        raise SystemExit(0 if run_once(worker_id=args.worker_id) else 2)
    if args.worker_id:
        # Useful for controlled local operations; normal service mode uses hostname + PID.
        while True:
            did_work = run_once(worker_id=args.worker_id)
            if not did_work:
                time.sleep(get_settings().worker_poll_seconds)
    else:
        serve_forever()
