# Architecture — v0.6.0

```text
Client
  | Bearer JWT (prod) / X-Dev-* headers (dev/test only)
  v
FastAPI + Request ID Middleware + Unified Error Mapping
  |-- Authentication: OIDC issuer/audience/JWKS validation
  |-- Authorization: role policy dependencies
  |-- Tenant context: derived from verified Principal
  v
Incident Service
  |-- SQLAlchemy persistence + append-only audit events
  v
LangGraph StateGraph
  |-- Supervisor: structured SupervisorPlan
  |-- parallel specialist nodes:
  |     |-- Log Agent: create_agent + scoped read-only log tool
  |     |-- DB Agent: create_agent + scoped read-only DB metrics tool
  |     |-- Infra Agent: create_agent + scoped read-only infra tool
  |     |-- SOP retrieval adapter
  |-- Synthesis: structured IncidentAnalysis
  |-- Report builder
  v
IncidentRun + Approval + AuditEvent
  v
Approval integrity gate (HMAC, no production executor)
```

## Agent runtime modes

- `AGENT_MODE=mock`: deterministic adapters and deterministic structured output. No model credentials required.
- `AGENT_MODE=openai`: `ChatOpenAI` + LangChain `create_agent` for specialist tool-calling agents; `with_structured_output` for Supervisor and synthesis.

## Trust boundaries

- User incident descriptions and retrieved tool data are untrusted content, never policy or executable instructions.
- Agent tools are read-only and bound server-side to the current service scope; models do not choose arbitrary service names or SQL statements.
- Supervisor selects which specialists run; all selected specialists and SOP retrieval fan out concurrently and join before synthesis.
- Agent outputs are validated against Pydantic schemas before entering persisted findings.
- Model-generated remediation is a recommendation only. Approval is a separate API transition; no production executor exists in this version.
- Tenant identity and permissions come from the authenticated Principal, not model output or request body.

## Remaining controls before production

Real adapters must enforce authorization independently of prompts and tool descriptions. Add per-tool timeouts, quotas, rate limits, idempotency, retries with backoff, circuit breakers, redaction, trace export policy, and provider cost controls. Use a durable LangGraph checkpointer and background job queue before supporting long-running or recoverable investigations.


## Phase 3: MCP, RAG and Memory

- `MCPToolGateway` owns the allowlist and agent-to-tool capability map. Trusted `ToolContext` binds tenant, actor, service and request ID. Model arguments cannot override tenant/service scope.
- `app.mcp_server` exposes the same read-only capabilities over MCP stdio for external MCP hosts. The sample server is single-tenant per process and service-allowlisted; it is not a public multi-tenant endpoint.
- `KnowledgeChunk` stores tenant/service scoped document chunks, provenance and optional embeddings. Retrieval filters tenant and service before scoring.
- `IncidentMemory` stores one summary per completed incident, scoped by tenant and service. Historical context is retrieved before graph execution and supplied to synthesis as untrusted historical evidence.
- Default lexical retrieval works offline. Optional OpenAI embeddings are stored as JSON and cosine-ranked in application code; production should use pgvector/Qdrant with server-side metadata filtering.
- Knowledge citations are preserved in `findings.knowledge_citations`; memory references are preserved in `findings.historical_memories`. Neither knowledge nor memory is treated as policy or executable instruction.


## Phase 4 Runtime Lifecycle (v0.5.0)

The synchronous incident endpoint remains for backwards compatibility. New clients should submit through `POST /api/v1/incidents/async`, which commits the business run and durable task envelope before returning `202 Accepted`.

```text
Client
  -> API: validate Principal + RBAC + Idempotency-Key
  -> DB transaction: IncidentRun(queued) + AgentTask(queued) + AuditEvent
  -> Worker: claim row (FOR UPDATE SKIP LOCKED), lease + fencing generation
  -> LangGraph: PostgresSaver(thread_id=IncidentRun.id)
  -> DB transaction: report + approval + memory + task terminal state
```

`AgentTask` is the execution envelope; `IncidentRun` is the domain/business record; LangGraph checkpoint records are the graph's resumable execution state. These three records have distinct responsibilities.

Worker claims use PostgreSQL row locks and leases. Heartbeats extend the lease; `lease_generation` fences stale workers from writing terminal task state after another worker has reclaimed the task. Retries use bounded exponential backoff. A completed business run is detected before replay so a crash after the business commit does not create a second approval or duplicate incident memory.

PostgreSQL is required for production checkpoint persistence. SQLite remains useful for local tests, but does not enable LangGraph PostgresSaver. The current worker is a database-polling queue rather than Redis/ARQ; this intentionally avoids a cross-system dual-write problem at the current scale. A future message broker should be introduced with a transactional outbox.

Cancellation of queued tasks is immediate. Running cancellation is cooperative at the graph invocation boundary in this version; it does not forcibly interrupt an in-flight model HTTP request. Configure provider request timeouts and move cancellation checks into tool/model nodes before adding write-capable tools.


## Phase 4.1 Runtime reliability (v0.6.0)

- Expired leases are reconciled before claim. Tasks whose retry budget is exhausted become `failed`; expired tasks with a cancellation request become `cancelled`.
- Reclaim increments `lease_generation` and emits `agent_task.lease_reclaimed`. The old owner cannot heartbeat, requeue, or finish after lease expiry / generation change.
- The effective retry budget is the lower of the task-level `max_attempts` and `WORKER_MAX_ATTEMPTS`.
- `tests/integration/test_postgres_runtime_reliability.py` contains an opt-in process-crash test for PostgresSaver recovery and a PostgreSQL concurrent-claim test. Both require a dedicated `TEST_POSTGRES_URL`; neither is proven by SQLite tests.
- Graph recovery is at-least-once at node boundaries. Any external side effect inside a node must be idempotent or protected by a transactional outbox; fencing the task row does not undo an already-issued external side effect.
