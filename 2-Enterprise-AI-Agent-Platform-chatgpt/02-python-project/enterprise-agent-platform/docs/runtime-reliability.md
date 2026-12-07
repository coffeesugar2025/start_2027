# Phase 4.1 — Runtime Reliability Acceptance

This phase validates the durable task worker and LangGraph checkpoint path under failure. It is an engineering acceptance harness, not a production certification.

## What is covered

- Expired worker leases are reclaimed with an incremented `lease_generation` fencing token.
- A stale worker cannot finish, renew, or schedule a retry after its lease expires or its generation is superseded.
- Expired tasks at their effective attempt limit become `failed`; expired tasks with a cancellation request become `cancelled`.
- The effective attempt limit is `min(agent_tasks.max_attempts, WORKER_MAX_ATTEMPTS)`.
- PostgreSQL checkpoint recovery is tested by abruptly terminating a child process inside a graph node, then invoking the same graph with the same `thread_id` from a fresh process. A completed upstream node must not be replayed.
- PostgreSQL lease recovery is tested by expiring a claimed task's lease and proving the stale generation cannot finish it.
- A process-level integration test launches the real `python -m app.services.runtime_worker --once` worker, waits until its committed claim is visible, sends SIGKILL (or the platform process-kill equivalent), expires the persisted lease, and launches a second real worker. It verifies task completion, a single Approval, a single IncidentMemory, and the lease-reclaim audit event.
- `SKIP LOCKED` is tested by holding a row lock on the oldest task in one transaction and requiring a second claimant to take the next unlocked task within a bounded lock timeout.

## Local unit suite

```bash
uv sync --extra dev
uv run python -m pytest -q
uv run ruff check app tests migrations scripts
```

The PostgreSQL lease/locking tests are skipped unless `TEST_POSTGRES_URL` is configured. The checkpoint crash test and full worker-process SIGKILL test additionally require the real LangGraph and PostgresSaver packages. The tests have independent skip conditions so missing LangGraph does not hide PostgreSQL-only lease/locking coverage.

## PostgreSQL integration test

Start PostgreSQL (for example with the repository's Compose service), then set a dedicated test database URL. Do not point this at a production database.

```bash
cp .env.example .env
docker compose up -d db
# Create a separate disposable test database; do not reuse the application's database.
docker compose exec db psql -U agent -d postgres -c "CREATE DATABASE agent_platform_test;"
export TEST_POSTGRES_URL='postgresql://agent:agent_local_only@127.0.0.1:5432/agent_platform_test'
uv sync --extra dev
uv run python -m pytest -q tests/integration/test_postgres_runtime_reliability.py
```

The checkpoint test creates/uses LangGraph's checkpoint tables via `PostgresSaver.setup()`. Use a dedicated disposable database: checkpoint rows are persistent and the test leaves its uniquely named thread behind for inspection. The worker lease and `SKIP LOCKED` tests create uniquely named task/run rows and clean them up.

## Worker process SIGKILL integration drill

The automated process-level drill is included in `tests/integration/test_postgres_runtime_reliability.py` as `test_real_worker_process_sigkill_then_second_worker_completes_once`.

```bash
export TEST_POSTGRES_URL='postgresql://agent:agent_local_only@127.0.0.1:5432/agent_platform_test'
uv run python -m pytest -vv tests/integration/test_postgres_runtime_reliability.py -k sigkill
```

The test seeds one queued IncidentRun/AgentTask, starts the actual worker module as a child process, and enables a test-only barrier that is accepted only when `APP_ENV=test` and `RUNTIME_CHAOS_TEST_MODE=true`. Once worker A has committed its claim, the test verifies its worker ID and generation, then kills the OS process without Python cleanup. It marks the persisted lease expired to avoid waiting for the configured 30-second lease, starts worker B as a separate process, and checks the full business flow. Expected assertions: task `succeeded`, attempts `2`, generation `2`, run `awaiting_approval`, exactly one Approval, exactly one IncidentMemory, and one `agent_task.lease_reclaimed` event.

The test-only pause hook is inert unless all explicit test-mode environment gates are set. Never enable it in a production deployment.

For multiple workers, run `docker compose up -d --scale worker=3 worker`. PostgreSQL `FOR UPDATE SKIP LOCKED` is the concurrency primitive; SQLite tests cannot validate this behavior. The integration suite contains a bounded row-lock contention test that proves a locked oldest task is skipped, not merely that two sequential claims return different rows.

For multiple workers, run `docker compose up -d --scale worker=3 worker`. PostgreSQL `FOR UPDATE SKIP LOCKED` is the concurrency primitive; SQLite tests cannot validate this behavior. The integration suite contains a bounded row-lock contention test that proves a locked oldest task is skipped, not merely that two sequential claims return different rows.

## Important semantics and limits

- Checkpoint recovery is **at-least-once at node boundaries**, not exactly-once side effects. A node that performs an external side effect and dies before its checkpoint is committed can run again. Such tools must use idempotency keys or a transactional outbox.
- The business transaction and task-terminal transaction remain separate. The worker's completed-business-state guard prevents replay after the Incident/Approval/Memory transaction committed, but this does not make arbitrary external side effects exactly-once.
- Cancellation is cooperative. It is checked before execution and after graph invocation; it does not interrupt an in-flight model request or synchronous tool call.
- Retry backoff is exponential (`2 ** attempt`, capped at 60 seconds) for caught exceptions. Abrupt process death is recovered after lease expiry.
- The checkpoint child-process test uses `os._exit(91)` to model abrupt process death inside a graph node. The new worker-process test separately kills an actual worker process after its database claim has committed.
- The crash drill validates checkpoint replay behavior, not model-provider timeout behavior or production infrastructure failover.
- Docker and a live PostgreSQL service are required for the real deployment drills. A passing SQLite suite is not evidence of PostgreSQL row-lock semantics.
