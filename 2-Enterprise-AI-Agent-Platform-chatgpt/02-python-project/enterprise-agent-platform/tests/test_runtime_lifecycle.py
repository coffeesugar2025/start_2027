from app.core.database import SessionLocal
from app.domain.models import AgentTask, IncidentRun


def test_async_submit_is_durable_and_idempotent(client, user_headers):
    payload = {"service_name": "order-service", "description": "Checkout requests time out repeatedly"}
    incoming_traceparent = "00-11111111111111111111111111111111-2222222222222222-01"
    first = client.post("/api/v1/incidents/async", headers={**user_headers,
                        "Idempotency-Key": "inc-001", "X-Request-ID": "request-for-task",
                        "traceparent": incoming_traceparent}, json=payload)
    assert first.status_code == 202, first.text
    body = first.json()
    assert body["status"] == "queued"
    second = client.post("/api/v1/incidents/async", headers={**user_headers, "Idempotency-Key": "inc-001"},
                         json=payload)
    assert second.status_code == 202
    assert second.json()["task_id"] == body["task_id"]
    conflict = client.post("/api/v1/incidents/async",
        headers={**user_headers, "Idempotency-Key": "inc-001"},
        json={"service_name": "payment-service", "description": "A different incident description"})
    assert conflict.status_code == 409
    with SessionLocal() as db:
        assert db.query(AgentTask).count() == 1
        task = db.query(AgentTask).filter_by(id=body["task_id"]).one()
        assert task.request_id == "request-for-task"
        assert task.traceparent is not None and task.traceparent.startswith(
            "00-11111111111111111111111111111111-"
        )
        run = db.query(IncidentRun).filter_by(id=body["run_id"]).one()
        assert run.status == "queued"


def test_task_tenant_isolation_and_queued_cancel(client, user_headers):
    response = client.post("/api/v1/incidents/async",
        headers={**user_headers, "Idempotency-Key": "inc-cancel"},
        json={"service_name": "order-service", "description": "Checkout requests time out"})
    task_id = response.json()["task_id"]
    other = {"X-Dev-User": "bob", "X-Dev-Tenant": "tenant-b"}
    assert client.get(f"/api/v1/tasks/{task_id}", headers=other).status_code == 404
    cancelled = client.post(f"/api/v1/tasks/{task_id}/cancel", headers=user_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    with SessionLocal() as db:
        run = db.query(IncidentRun).filter_by(id=response.json()["run_id"]).one()
        assert run.status == "cancelled"


def test_worker_executes_queued_task_and_persists_terminal_state(client, user_headers):
    from app.services.runtime_worker import run_once
    response = client.post("/api/v1/incidents/async",
        headers={**user_headers, "Idempotency-Key": "inc-worker"},
        json={"service_name": "order-service", "description": "Checkout requests time out"})
    task_id = response.json()["task_id"]
    assert run_once(worker_id="test-worker") is True
    from app.core.observability import METRICS
    assert 'agent_tasks_finished_total{outcome="succeeded"}' in METRICS.render()
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        run = db.query(IncidentRun).filter_by(id=task.run_id).one()
        assert task.status == "succeeded"
        assert run.status == "awaiting_approval"


def _create_running_task(db, *, attempts=1, max_attempts=3, cancel_requested=False):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4
    run_id, task_id = str(uuid4()), str(uuid4())
    run = IncidentRun(
        id=run_id, tenant_id="tenant-a", requester_id="alice",
        service_name="order-service", description="worker lease recovery test",
        status="running",
    )
    task = AgentTask(
        id=task_id, run_id=run_id, tenant_id="tenant-a",
        idempotency_key=f"lease-{task_id}", request_hash="a" * 64,
        status="running", attempts=attempts, max_attempts=max_attempts,
        worker_id="old-worker", lease_generation=7,
        lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
        cancel_requested=cancel_requested,
    )
    db.add_all([run, task])
    db.commit()
    return task_id, run_id


def test_expired_lease_is_reclaimed_with_new_fencing_generation(client):
    from app.services.runtime_worker import _claim_one, _finish
    with SessionLocal() as db:
        task_id, _ = _create_running_task(db)
        claimed = _claim_one(db, "new-worker", lease_seconds=60, max_attempts=3)
        assert claimed is not None
        assert claimed[0] == task_id
        assert claimed[2:5] == (2, 3, 8)
        assert claimed[5] == 20000

    # The old worker's completion must not overwrite the new owner's task.
    _finish(task_id, worker_id="old-worker", generation=7, status="succeeded")
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        assert task.status == "running"
        assert task.worker_id == "new-worker"
        assert task.lease_generation == 8


def test_expired_lease_at_attempt_limit_becomes_failed(client):
    from app.services.runtime_worker import _claim_one
    with SessionLocal() as db:
        task_id, run_id = _create_running_task(db, attempts=3, max_attempts=3)
        assert _claim_one(db, "recovery-worker", lease_seconds=60, max_attempts=3) is None
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        run = db.query(IncidentRun).filter_by(id=run_id).one()
        assert task.status == "failed"
        assert task.worker_id is None
        assert task.last_error_code == "WorkerLeaseExpired"
        assert run.status == "failed"


def test_expired_lease_with_cancel_request_becomes_cancelled(client):
    from app.services.runtime_worker import _claim_one
    with SessionLocal() as db:
        task_id, run_id = _create_running_task(db, cancel_requested=True)
        assert _claim_one(db, "recovery-worker", lease_seconds=60, max_attempts=3) is None
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        run = db.query(IncidentRun).filter_by(id=run_id).one()
        assert task.status == "cancelled"
        assert task.worker_id is None
        assert run.status == "cancelled"


def test_worker_exception_schedules_retry_with_backoff(client, monkeypatch):
    from app.services import runtime_worker
    response = client.post("/api/v1/incidents/async",
        headers={"X-Dev-User": "alice", "X-Dev-Tenant": "tenant-a", "Idempotency-Key": "inc-retry"},
        json={"service_name": "order-service", "description": "Checkout requests time out"})
    task_id = response.json()["task_id"]

    def fail_execution(*args, **kwargs):
        raise RuntimeError("transient model provider failure")

    monkeypatch.setattr(runtime_worker, "execute_existing_incident", fail_execution)
    assert runtime_worker.run_once(worker_id="retry-worker") is True
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        assert task.status == "queued"
        assert task.attempts == 1
        assert task.worker_id is None
        assert task.next_attempt_at is not None
        assert task.last_error_code == "RuntimeError"


def test_worker_commit_gap_does_not_duplicate_approval_or_memory(client, monkeypatch):
    from app.domain.models import Approval, IncidentMemory
    from app.services import runtime_worker
    response = client.post("/api/v1/incidents/async",
        headers={
            "X-Dev-User": "alice", "X-Dev-Tenant": "tenant-a",
            "Idempotency-Key": "inc-commit-gap",
        },
        json={"service_name": "order-service", "description": "Checkout requests time out"})
    task_id, run_id = response.json()["task_id"], response.json()["run_id"]

    real_finish = runtime_worker._finish
    def crash_before_task_terminal_commit(*args, **kwargs):
        raise RuntimeError("simulated worker crash after business commit")

    monkeypatch.setattr(runtime_worker, "_finish", crash_before_task_terminal_commit)
    assert runtime_worker.run_once(worker_id="gap-worker") is True
    with SessionLocal() as db:
        assert db.query(Approval).filter_by(run_id=run_id).count() == 1
        assert db.query(IncidentMemory).filter_by(run_id=run_id).count() == 1
        task = db.query(AgentTask).filter_by(id=task_id).one()
        assert task.status == "queued"
        # Bypass the configured backoff window to drive the recovery path immediately.
        from datetime import datetime, timedelta, timezone
        task.next_attempt_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    monkeypatch.setattr(runtime_worker, "_finish", real_finish)
    assert runtime_worker.run_once(worker_id="recovery-worker") is True
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        assert task.status == "succeeded"
        assert db.query(Approval).filter_by(run_id=run_id).count() == 1
        assert db.query(IncidentMemory).filter_by(run_id=run_id).count() == 1


def test_async_submit_accepts_priority_and_token_budget(client, user_headers):
    response = client.post(
        "/api/v1/incidents/async",
        headers={**user_headers, "Idempotency-Key": "priority-budget-001"},
        json={"service_name": "order-service", "description": "Checkout requests time out",
              "priority": 7, "token_budget": 5000},
    )
    assert response.status_code == 202, response.text
    assert response.json()["priority"] == 7
    assert response.json()["token_budget"] == 5000
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=response.json()["task_id"]).one()
        assert task.priority == 7
        assert task.token_budget == 5000


def test_worker_claim_respects_priority_and_global_concurrency_limit(client):
    from uuid import uuid4
    from app.services.runtime_worker import _claim_one
    with SessionLocal() as db:
        created = []
        for priority in (1, 9):
            run_id, task_id = str(uuid4()), str(uuid4())
            db.add(IncidentRun(id=run_id, tenant_id="tenant-priority", requester_id="alice",
                               service_name="order-service", description="priority test", status="queued"))
            db.add(AgentTask(id=task_id, run_id=run_id, tenant_id="tenant-priority",
                             idempotency_key=f"priority-{task_id}", request_hash="f" * 64,
                             status="queued", priority=priority, attempts=0, max_attempts=3))
            created.append(task_id)
        db.commit()
        claimed = _claim_one(db, "priority-worker", 60, 3,
                              max_concurrent_tasks=1, max_concurrent_tasks_per_tenant=1)
        assert claimed[0] == created[1]
        assert _claim_one(db, "blocked-worker", 60, 3,
                          max_concurrent_tasks=1, max_concurrent_tasks_per_tenant=1) is None


def test_worker_claim_skips_tenant_at_concurrency_limit(client):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4
    from app.services.runtime_worker import _claim_one
    with SessionLocal() as db:
        active_run, active_task = str(uuid4()), str(uuid4())
        queued_run_a, queued_task_a = str(uuid4()), str(uuid4())
        queued_run_b, queued_task_b = str(uuid4()), str(uuid4())
        db.add_all([
            IncidentRun(id=active_run, tenant_id="tenant-a", requester_id="alice",
                        service_name="svc", description="active", status="running"),
            AgentTask(id=active_task, run_id=active_run, tenant_id="tenant-a",
                      idempotency_key="active-cap", request_hash="1" * 64, status="running",
                      attempts=1, max_attempts=3, worker_id="existing-worker",
                      lease_generation=1, lease_expires_at=datetime.now(timezone.utc)+timedelta(minutes=2)),
            IncidentRun(id=queued_run_a, tenant_id="tenant-a", requester_id="alice",
                        service_name="svc", description="queued a", status="queued"),
            AgentTask(id=queued_task_a, run_id=queued_run_a, tenant_id="tenant-a",
                      idempotency_key="queued-cap-a", request_hash="2" * 64, status="queued"),
            IncidentRun(id=queued_run_b, tenant_id="tenant-b", requester_id="bob",
                        service_name="svc", description="queued b", status="queued"),
            AgentTask(id=queued_task_b, run_id=queued_run_b, tenant_id="tenant-b",
                      idempotency_key="queued-cap-b", request_hash="3" * 64, status="queued"),
        ])
        db.commit()
        claimed = _claim_one(db, "tenant-cap-worker", 60, 3,
                             max_concurrent_tasks=5, max_concurrent_tasks_per_tenant=1)
        assert claimed is not None and claimed[0] == queued_task_b


def test_usage_tracker_enforces_budget_and_records_actual_cost():
    from app.services.runtime_governance import UsageTracker, TokenBudgetExceeded
    persisted = []
    tracker = UsageTracker(token_budget=1000, max_output_tokens=200,
                           model="test-model", input_cost_per_1k=0.01,
                           output_cost_per_1k=0.02, persist=persisted.append)
    tracker.reserve("call-1", "x" * 100)
    tracker.record(25, 10)
    tracker.release("call-1")
    assert tracker.total_tokens == 35
    assert persisted[0].estimated_cost_usd == 0.00045
    tracker.token_budget = 100
    try:
        tracker.reserve("call-2", "x" * 1000)
    except TokenBudgetExceeded:
        pass
    else:
        raise AssertionError("Expected token budget guard to reject the next model call")


def test_runtime_task_deadline_is_checked():
    import time
    from app.services.runtime_governance import UsageTracker, runtime_execution_context, check_task_deadline, RuntimeTaskTimeout
    tracker = UsageTracker(token_budget=1000, max_output_tokens=100, model="test",
                            input_cost_per_1k=None, output_cost_per_1k=None, persist=lambda record: None)
    try:
        with runtime_execution_context(0.01, tracker):
            time.sleep(0.02)
            check_task_deadline()
    except RuntimeTaskTimeout:
        pass
    else:
        raise AssertionError("Expected task deadline to be enforced")


def test_usage_persistence_creates_ledger_and_aggregates_task_totals(client):
    from uuid import uuid4
    from app.domain.models import AgentUsageRecord
    from app.services.runtime_worker import _persist_usage
    from app.services.runtime_governance import UsageRecord
    with SessionLocal() as db:
        run_id, task_id = str(uuid4()), str(uuid4())
        db.add(IncidentRun(id=run_id, tenant_id="tenant-usage", requester_id="alice",
                           service_name="order-service", description="usage test", status="queued"))
        db.add(AgentTask(id=task_id, run_id=run_id, tenant_id="tenant-usage",
                         idempotency_key="usage-ledger", request_hash="9" * 64,
                         status="queued", token_budget=5000))
        db.commit()
    _persist_usage(task_id, run_id, UsageRecord(
        provider="openai", model="gpt-test", input_tokens=120,
        output_tokens=30, total_tokens=150, estimated_cost_usd=0.0015,
    ))
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(id=task_id).one()
        usage = db.query(AgentUsageRecord).filter_by(task_id=task_id).one()
        assert (task.input_tokens, task.output_tokens, task.total_tokens) == (120, 30, 150)
        assert task.estimated_cost_usd == 0.0015
        assert usage.model == "gpt-test"
        assert usage.total_tokens == 150
