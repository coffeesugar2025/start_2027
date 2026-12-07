"""Opt-in integration tests requiring a real PostgreSQL and LangGraph install."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
try:
    LANGGRAPH_AVAILABLE = importlib.util.find_spec("langgraph") is not None
except (ImportError, ValueError):
    LANGGRAPH_AVAILABLE = False

POSTGRES_REQUIRED = pytest.mark.skipif(
    not POSTGRES_URL, reason="requires a dedicated TEST_POSTGRES_URL PostgreSQL database"
)
LANGGRAPH_REQUIRED = pytest.mark.skipif(
    not LANGGRAPH_AVAILABLE, reason="requires the real LangGraph and PostgresSaver packages"
)


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "chaos" / "checkpoint_crash_recovery.py"


@POSTGRES_REQUIRED
@LANGGRAPH_REQUIRED
def test_postgres_checkpoint_resumes_after_abrupt_process_exit(tmp_path):
    thread_id = f"crash-recovery-{uuid4()}"
    marker = tmp_path / "completed_nodes.txt"
    env = os.environ.copy()
    env["TEST_POSTGRES_URL"] = POSTGRES_URL
    env["LANGGRAPH_STRICT_MSGPACK"] = "true"

    crashed = subprocess.run(
        [sys.executable, str(SCRIPT), "crash", thread_id, str(marker)],
        cwd=ROOT, env=env, check=False, timeout=90,
    )
    assert crashed.returncode == 91

    resumed = subprocess.run(
        [sys.executable, str(SCRIPT), "resume", thread_id, str(marker)],
        cwd=ROOT, env=env, check=False, timeout=90,
    )
    assert resumed.returncode == 0
    assert marker.read_text(encoding="utf-8").splitlines() == ["step_one"]


@POSTGRES_REQUIRED
def test_postgres_skip_locked_claims_distinct_tasks_concurrently():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.domain.models import AgentTask, IncidentRun
    from app.services.runtime_worker import _claim_one

    database_url = POSTGRES_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(database_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = f"runtime-acceptance-{uuid4()}"
    run_ids = [str(uuid4()), str(uuid4())]
    task_ids = [str(uuid4()), str(uuid4())]
    try:
        Base.metadata.create_all(engine)
        with Session() as db:
            for index in range(2):
                db.add(IncidentRun(
                    id=run_ids[index], tenant_id=tenant_id, requester_id="acceptance",
                    service_name="order-service", description="SKIP LOCKED test", status="queued",
                ))
                db.add(AgentTask(
                    id=task_ids[index], run_id=run_ids[index], tenant_id=tenant_id,
                    idempotency_key=f"claim-{index}", request_hash="b" * 64,
                    status="queued", attempts=0, max_attempts=3,
                ))
            db.commit()

        barrier = Barrier(2)
        def claim(worker_id):
            barrier.wait(timeout=10)
            with Session() as db:
                return _claim_one(db, worker_id, lease_seconds=60, max_attempts=3)

        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(claim, ["pg-worker-a", "pg-worker-b"]))
        claimed_ids = {claim[0] for claim in claims if claim is not None}
        assert claimed_ids == set(task_ids)
    finally:
        with Session() as db:
            db.query(AgentTask).filter(AgentTask.id.in_(task_ids)).delete(synchronize_session=False)
            db.query(IncidentRun).filter(IncidentRun.id.in_(run_ids)).delete(
                synchronize_session=False
            )
            db.commit()
        engine.dispose()


@POSTGRES_REQUIRED
def test_postgres_worker_reclaims_expired_lease_and_fences_stale_worker(monkeypatch):
    """Model SIGKILL by expiring worker A's durable lease, then verify fencing."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.domain.models import AgentTask, IncidentRun
    from app.services import runtime_worker
    from app.services.runtime_worker import _claim_one, _finish

    database_url = POSTGRES_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(database_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(runtime_worker, "SessionLocal", Session)
    tenant_id = f"runtime-reclaim-{uuid4()}"
    run_id, task_id = str(uuid4()), str(uuid4())
    try:
        Base.metadata.create_all(engine)
        with Session() as db:
            db.add(IncidentRun(
                id=run_id, tenant_id=tenant_id, requester_id="acceptance",
                service_name="order-service", description="lease reclaim test", status="queued",
            ))
            db.add(AgentTask(
                id=task_id, run_id=run_id, tenant_id=tenant_id,
                idempotency_key=f"reclaim-{uuid4()}", request_hash="c" * 64,
                status="queued", attempts=0, max_attempts=3,
            ))
            db.commit()

        with Session() as db:
            first = _claim_one(db, "pg-worker-a", lease_seconds=30, max_attempts=3)
        assert first is not None and first[0] == task_id
        first_generation = first[4]

        # A hard-killed process cannot run its finally block or release the lease.
        with Session() as db:
            task = db.query(AgentTask).filter(AgentTask.id == task_id).one()
            task.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()

        with Session() as db:
            second = _claim_one(db, "pg-worker-b", lease_seconds=30, max_attempts=3)
        assert second is not None and second[0] == task_id
        assert second[4] == first_generation + 1

        # The stale worker's completion must be ignored after generation fencing.
        _finish(task_id, worker_id="pg-worker-a", generation=first_generation, status="succeeded")
        with Session() as db:
            task = db.query(AgentTask).filter(AgentTask.id == task_id).one()
            assert task.status == "running"
            assert task.worker_id == "pg-worker-b"
            assert task.lease_generation == second[4]

        _finish(task_id, worker_id="pg-worker-b", generation=second[4], status="succeeded")
        with Session() as db:
            task = db.query(AgentTask).filter(AgentTask.id == task_id).one()
            assert task.status == "succeeded"
            assert task.worker_id is None
    finally:
        with Session() as db:
            db.query(AgentTask).filter(AgentTask.id == task_id).delete(synchronize_session=False)
            db.query(IncidentRun).filter(IncidentRun.id == run_id).delete(synchronize_session=False)
            db.commit()
        engine.dispose()


@POSTGRES_REQUIRED
def test_postgres_skip_locked_skips_a_row_held_by_another_transaction():
    """Hold the oldest task row; a claimant must take the next unlocked row."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.domain.models import AgentTask, IncidentRun
    from app.services.runtime_worker import _claim_one

    database_url = POSTGRES_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(database_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = f"runtime-skip-locked-{uuid4()}"
    run_ids = [str(uuid4()), str(uuid4())]
    task_ids = [str(uuid4()), str(uuid4())]
    blocker = engine.connect()
    transaction = blocker.begin()
    try:
        Base.metadata.create_all(engine)
        now = datetime.now(timezone.utc)
        with Session() as db:
            for index in range(2):
                db.add(IncidentRun(
                    id=run_ids[index], tenant_id=tenant_id, requester_id="acceptance",
                    service_name="order-service", description="SKIP LOCKED row test", status="queued",
                ))
                db.add(AgentTask(
                    id=task_ids[index], run_id=run_ids[index], tenant_id=tenant_id,
                    idempotency_key=f"locked-{index}", request_hash="d" * 64,
                    status="queued", attempts=0, max_attempts=3,
                    created_at=now - timedelta(seconds=10 - index),
                ))
            db.commit()

        # Lock the oldest queued task without committing the lock holder.
        blocker.execute(
            text("UPDATE agent_tasks SET last_error = 'held' WHERE id = :task_id"),
            {"task_id": task_ids[0]},
        )
        with Session() as db:
            db.execute(text("SET lock_timeout = '2s'"))
            claimed = _claim_one(db, "pg-worker-skip-locked", lease_seconds=30, max_attempts=3)
        assert claimed is not None
        assert claimed[0] == task_ids[1]
    finally:
        transaction.rollback()
        blocker.close()
        with Session() as db:
            db.query(AgentTask).filter(AgentTask.id.in_(task_ids)).delete(synchronize_session=False)
            db.query(IncidentRun).filter(IncidentRun.id.in_(run_ids)).delete(
                synchronize_session=False
            )
            db.commit()
        engine.dispose()


@POSTGRES_REQUIRED
@LANGGRAPH_REQUIRED
def test_real_worker_process_sigkill_then_second_worker_completes_once(tmp_path):
    """Launch the actual worker module, kill it after claim, then recover with worker B."""
    import signal
    import time
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.database import Base
    from app.domain.models import AgentTask, Approval, AuditEvent, IncidentMemory, IncidentRun

    database_url = POSTGRES_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(database_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = f"runtime-sigkill-{uuid4()}"
    run_id, task_id = str(uuid4()), str(uuid4())
    ready_file = tmp_path / "worker-a-claimed.txt"
    release_file = tmp_path / "worker-a-release.txt"

    child_env = os.environ.copy()
    child_env.update({
        "DATABASE_URL": database_url,
        "CHECKPOINT_DATABASE_URL": database_url,
        "APP_ENV": "test",
        "AGENT_MODE": "mock",
        "WORKER_LEASE_SECONDS": "30",
        "WORKER_MAX_ATTEMPTS": "3",
        "LANGGRAPH_STRICT_MSGPACK": "true",
        "RUNTIME_CHAOS_TEST_MODE": "true",
        "RUNTIME_CHAOS_READY_FILE": str(ready_file),
        "RUNTIME_CHAOS_RELEASE_FILE": str(release_file),
        "RUNTIME_CHAOS_WAIT_SECONDS": "120",
    })
    worker_a = None
    try:
        Base.metadata.create_all(engine)
        with Session() as db:
            db.add(IncidentRun(
                id=run_id, tenant_id=tenant_id, requester_id="acceptance-user",
                service_name="order-service", description="SIGKILL worker recovery drill",
                status="queued",
            ))
            db.add(AgentTask(
                id=task_id, run_id=run_id, tenant_id=tenant_id,
                idempotency_key=f"sigkill-{uuid4()}", request_hash="e" * 64,
                status="queued", attempts=0, max_attempts=3,
            ))
            db.commit()

        worker_a = subprocess.Popen(
            [sys.executable, "-m", "app.services.runtime_worker", "--once",
             "--worker-id", "sigkill-worker-a"],
            cwd=ROOT, env=child_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.monotonic() + 30
        while not ready_file.exists() and time.monotonic() < deadline:
            if worker_a.poll() is not None:
                output = worker_a.stdout.read() if worker_a.stdout else ""
                pytest.fail(f"Worker A exited before claim barrier (code={worker_a.returncode}): {output}")
            time.sleep(0.05)
        assert ready_file.exists(), "Worker A did not commit its task claim in time"

        with Session() as db:
            claimed = db.query(AgentTask).filter(AgentTask.id == task_id).one()
            assert claimed.status == "running"
            assert claimed.worker_id == "sigkill-worker-a"
            first_generation = claimed.lease_generation
            assert first_generation == 1

        # Kill the real worker process without allowing Python cleanup/finally handlers.
        if os.name == "posix":
            worker_a.send_signal(signal.SIGKILL)
        else:
            worker_a.kill()
        worker_a.wait(timeout=10)
        assert worker_a.returncode != 0

        # Make the persisted lease immediately reclaimable; no 30-second sleep is needed.
        with Session() as db:
            claimed = db.query(AgentTask).filter(AgentTask.id == task_id).one()
            claimed.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()

        recovery = subprocess.run(
            [sys.executable, "-m", "app.services.runtime_worker", "--once",
             "--worker-id", "sigkill-worker-b"],
            cwd=ROOT, env={k: v for k, v in child_env.items() if not k.startswith("RUNTIME_CHAOS_")},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90,
        )
        assert recovery.returncode == 0, recovery.stdout

        with Session() as db:
            task = db.query(AgentTask).filter(AgentTask.id == task_id).one()
            run = db.query(IncidentRun).filter(IncidentRun.id == run_id).one()
            assert task.status == "succeeded"
            assert task.attempts == 2
            assert task.lease_generation == first_generation + 1
            assert task.worker_id is None
            assert run.status == "awaiting_approval"
            assert db.query(Approval).filter(Approval.run_id == run_id).count() == 1
            assert db.query(IncidentMemory).filter(IncidentMemory.run_id == run_id).count() == 1
            assert db.query(AuditEvent).filter(
                AuditEvent.resource_id == task_id,
                AuditEvent.action == "agent_task.lease_reclaimed",
            ).count() == 1
    finally:
        if worker_a is not None and worker_a.poll() is None:
            worker_a.kill()
            worker_a.wait(timeout=10)
        with Session() as db:
            db.query(IncidentMemory).filter(IncidentMemory.run_id == run_id).delete(
                synchronize_session=False
            )
            db.query(Approval).filter(Approval.run_id == run_id).delete(
                synchronize_session=False
            )
            db.query(AuditEvent).filter(AuditEvent.resource_id == task_id).delete(
                synchronize_session=False
            )
            db.query(AgentTask).filter(AgentTask.id == task_id).delete(synchronize_session=False)
            db.query(IncidentRun).filter(IncidentRun.id == run_id).delete(synchronize_session=False)
            db.commit()
        engine.dispose()


@POSTGRES_REQUIRED
def test_postgres_global_concurrency_cap_serializes_claim_decisions():
    """Two real workers race to claim, but the configured global cap permits only one."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base
    from app.domain.models import AgentTask, IncidentRun
    from app.services.runtime_worker import _claim_one

    database_url = POSTGRES_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(database_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = f"runtime-global-cap-{uuid4()}"
    run_ids = [str(uuid4()), str(uuid4())]
    task_ids = [str(uuid4()), str(uuid4())]
    try:
        Base.metadata.create_all(engine)
        with Session() as db:
            for index in range(2):
                db.add(IncidentRun(
                    id=run_ids[index], tenant_id=tenant_id, requester_id="acceptance",
                    service_name="order-service", description="global concurrency cap test",
                    status="queued",
                ))
                db.add(AgentTask(
                    id=task_ids[index], run_id=run_ids[index], tenant_id=tenant_id,
                    idempotency_key=f"global-cap-{index}-{uuid4()}", request_hash="f" * 64,
                    status="queued", attempts=0, max_attempts=3,
                ))
            db.commit()

        barrier = Barrier(2)
        def claim(worker_id):
            barrier.wait(timeout=10)
            with Session() as db:
                return _claim_one(
                    db, worker_id, lease_seconds=60, max_attempts=3,
                    max_concurrent_tasks=1, max_concurrent_tasks_per_tenant=1,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(claim, ["pg-cap-worker-a", "pg-cap-worker-b"]))
        assert sum(claim is not None for claim in claims) == 1
        with Session() as db:
            running = db.query(AgentTask).filter(
                AgentTask.tenant_id == tenant_id, AgentTask.status == "running"
            ).count()
            assert running == 1
    finally:
        with Session() as db:
            db.query(AgentTask).filter(AgentTask.id.in_(task_ids)).delete(synchronize_session=False)
            db.query(IncidentRun).filter(IncidentRun.id.in_(run_ids)).delete(
                synchronize_session=False
            )
            db.commit()
        engine.dispose()
