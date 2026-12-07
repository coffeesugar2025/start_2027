# Phase 4.2 — Agent Runtime Resource Governance

## Goals

This phase adds controls around the durable `AgentTask` envelope without changing the business meaning of `IncidentRun` or the LangGraph checkpoint thread.

## Control model

```text
Async Incident API
  |-- priority (-10..10)
  |-- token_budget (request override or configured default)
  v
AgentTask (durable envelope)
  |-- global concurrency cap
  |-- per-tenant concurrency cap
  |-- deadline / attempt budget
  |-- token counters / estimated cost
  v
Runtime Worker
  |-- priority-aware claim
  |-- serialized claim coordinator (PostgreSQL row lock)
  |-- lease + heartbeat + fencing (Phase 4.1)
  |-- task deadline context
  |-- LLM output cap + usage callbacks
  v
LangGraph / LangChain Model Calls
  |-- prompt estimate + output reservation
  |-- provider usage metadata
  v
AgentUsageRecord (one row per observed model call)
  + AgentTask aggregate counters
```

## Scheduling and concurrency

- Queue order is `priority DESC, created_at ASC`.
- Priority is an integer from -10 to 10. This is a scheduling hint, not an authorization attribute.
- `runtime_coordinators(id=1)` is a singleton PostgreSQL row locked during the claim decision. Claimers therefore evaluate active counts serially and commit the new `running` task before releasing the coordinator lock.
- `RUNTIME_MAX_CONCURRENT_TASKS` is the global active-task ceiling.
- `RUNTIME_MAX_CONCURRENT_TASKS_PER_TENANT` prevents one tenant from occupying all global capacity.
- If the highest-priority candidate belongs to a tenant at its cap, the claim loop considers the next eligible tenant.
- SQLite ignores `SELECT FOR UPDATE`; SQLite tests verify business logic only, not distributed concurrency correctness.
- Priority aging is not implemented. A continuously busy high-priority queue can starve lower-priority work; add aging or weighted fair scheduling before a latency-sensitive multi-tenant rollout.

## Deadline and timeout semantics

- `RUNTIME_TASK_TIMEOUT_SECONDS` establishes a monotonic deadline for each attempt.
- LangGraph nodes check the deadline at their boundaries.
- `AGENT_TIMEOUT_SECONDS` remains the provider request timeout ceiling. The model request timeout is clamped to the remaining task deadline.
- A synchronous external tool must enforce its own network timeout. Python cannot safely preempt arbitrary in-flight synchronous code.
- A task timeout is handled through the existing retry policy. The next attempt receives a fresh task deadline.

## Token budget semantics

- `AGENT_TASK_TOKEN_BUDGET` is the default async-task budget; a request may override it within schema bounds.
- `AGENT_MAX_OUTPUT_TOKENS` caps each model response. For a smaller per-task budget, the worker lowers the per-call output cap to at most one third of that task budget (minimum 64 tokens).
- Before a model call, a callback reserves estimated prompt tokens (`ceil(prompt_characters / 4)`) plus the output cap. Reservations are synchronized across parallel model calls within the task.
- On completion, provider-reported input/output usage replaces the reservation and is persisted.
- Prompt-token preflight is approximate and not tokenizer-exact. It is a best-effort application guard, not a provider-enforced hard billing cap. The provider-side output cap remains the hard per-call generation bound.
- A task that cannot reserve enough budget fails without starting the next model call. It is not retried because retrying the same budget would not help.

## Cost accounting

- Each observed LLM completion creates an `agent_usage_records` row.
- `agent_tasks.input_tokens`, `output_tokens`, and `total_tokens` aggregate observed usage.
- USD estimates are calculated only when both `OPENAI_INPUT_COST_PER_1K_USD` and `OPENAI_OUTPUT_COST_PER_1K_USD` are explicitly configured.
- Price-card settings must be refreshed by the operator when model/provider pricing changes. The estimate is not an invoice.
- If provider usage metadata is absent, the call is not assigned invented token counts.
- Current durable usage collection is attached to the asynchronous Worker path. The synchronous `/incidents` compatibility endpoint is not yet included in this ledger.

## API example

```json
{
  "service_name": "order-service",
  "description": "Checkout requests are timing out",
  "priority": 5,
  "token_budget": 8000
}
```

Task status now returns priority, token budget, input/output/total tokens and estimated cost.

## Configuration

```dotenv
RUNTIME_MAX_CONCURRENT_TASKS=8
RUNTIME_MAX_CONCURRENT_TASKS_PER_TENANT=3
RUNTIME_TASK_TIMEOUT_SECONDS=300
AGENT_TASK_TOKEN_BUDGET=20000
AGENT_MAX_OUTPUT_TOKENS=2048
OPENAI_INPUT_COST_PER_1K_USD=
OPENAI_OUTPUT_COST_PER_1K_USD=
```

## Verification

```bash
uv run python -m pytest -q
uv run alembic upgrade head
uv run alembic check
```

PostgreSQL concurrency caps require the real PostgreSQL integration environment. SQLite passing tests must not be reported as proof of multi-worker locking.

## Deferred work

- Provider/tokenizer-specific exact prompt counting.
- Provider-side cumulative budget enforcement across multiple model calls.
- Budget reservation persisted across process crashes (current in-flight reservations are process-local; completed usage is durable).
- Priority aging / weighted fair queueing.
- Prometheus metrics, queue wait histograms, P95/P99 dashboards.
- Synchronous endpoint usage ledger.
- Distributed circuit breaker and provider-level quota coordination.
