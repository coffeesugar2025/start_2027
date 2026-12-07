# Observability Engineering (v0.8.0)

## Signal architecture

- **Logs:** JSON logs carry `request_id`, `trace_id`, `span_id`, `task_id`, and `run_id` from `ContextVar`. The formatter applies a key-based redaction policy and intentionally excludes prompts, incident descriptions, auth headers, and raw tool payloads.
- **Traces:** W3C Trace Context (`traceparent`) is accepted at the API boundary. A durable async task stores the server request's traceparent and request ID. The Worker extracts that context before opening its task span, so the graph and downstream LLM/MCP/RAG spans remain in the same distributed trace.
- **Metrics:** `/metrics` exposes Prometheus text format for API-process signals. When OTLP is enabled, SDK counters and histograms from API and Worker processes are exported to the Collector; the Collector exposes an additional Prometheus scrape endpoint.

## Correlation identifiers

| Identifier | Scope | Lifecycle |
|---|---|---|
| Request ID | One inbound HTTP request | Client-provided safe value or server-generated UUID |
| Trace ID | Distributed operation | W3C trace context; preserved into durable task envelope |
| Span ID | One operation | New ID per nested operation |
| Task ID | Durable asynchronous job | Database `agent_tasks.id` |
| Run ID | Business incident investigation | Database `incident_runs.id` |

The traceparent persisted on `agent_tasks` is the API server span context, not the untrusted raw inbound header. A retry/reclaimed task starts a new Worker span under the same originating trace; attempts can therefore be distinguished by their span timestamps and task attempt metadata.

## Instrumented boundaries

- HTTP request middleware
- Worker task execution
- LangGraph graph invocation
- Supervisor planning, specialist agent, incident synthesis (real model path)
- SOP retrieval and incident-memory retrieval
- MCP Tool Gateway invocation

Mock model mode does not emit LLM provider spans or token usage because no provider call occurs. Tool and graph spans still run through the simulated workflow.

## Metrics and cardinality

| Metric | Type | Labels |
|---|---|---|
| `http_requests_total` | Counter | method, route, status |
| `http_request_duration_seconds` | Histogram | method, route |
| `agent_spans_total` | Counter | operation, outcome |
| `agent_span_duration_seconds` | Histogram | operation |
| `agent_tool_calls_total` | Counter | operation, outcome |
| `agent_tasks_finished_total` | Counter | outcome |
| `agent_llm_input_tokens_total` / `agent_llm_output_tokens_total` | Counter | provider |
| `agent_llm_estimated_cost_usd_total` | Counter | provider |

Only fixed low-cardinality labels are accepted: `method`, `route`, `status`, `operation`, `provider`, `outcome`, `agent`. Do not add task, run, user, tenant, request, trace, prompt, or arbitrary service identifiers as metric labels. Put such correlation values in traces/logs under the applicable access and retention policy.

Histograms expose cumulative buckets and `_count` / `_sum`, allowing Prometheus `histogram_quantile` for P95/P99. Histogram aggregates use fixed buckets rather than retaining every raw observation. Worker metrics are best-effort telemetry, not the durable task/usage ledger. The in-process registry is intentionally lightweight and suitable for this learning platform; production deployments with multiple API replicas should retain per-process scraping or replace it with a well-tested Prometheus client multiprocess strategy. OTLP metrics from API and Worker are aggregated by the Collector.

## SLO starter rules

The included alert rules are examples, not an agreed production SLO:

- HTTP 5xx ratio above 2% for 5 minutes.
- HTTP P95 latency above 1.5 seconds for 10 minutes.

Before production, define service-specific SLIs, availability/latency objectives, measurement windows, exclusions, error budgets, and alert routing. Do not infer business-task success from HTTP 202 acceptance; track task completion and business outcome separately.

## Run locally

```bash
uv sync --extra dev --extra observability
cp .env.example .env
# Set OTEL_ENABLED=true and OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
docker compose up --build -d
docker compose --profile observability up -d
```

The `observability` profile contains Collector, Prometheus, Tempo, and Grafana. Prometheus scrapes the API `/metrics` endpoint and the Collector's Prometheus exporter. Tempo stores traces locally for development. Configure Grafana Prometheus and Tempo data sources through provisioning files.

If OTEL is disabled, `/metrics` and structured logs still work without an external backend. If the SDK/exporter is unavailable or Collector is down, the application does not fail startup; exporter errors are logged. For production, configure TLS/authenticated OTLP, persistent backend storage, retention, sampling, resource limits, alert routing, and secret-safe log/trace policies.

## Validation boundaries

Unit tests cover traceparent parsing, context reset, API headers, async trace envelope persistence, label allowlisting, Prometheus exposition, span outcomes, and basic sensitive-key redaction. They do not prove real OTLP transport, Tempo persistence, Grafana provisioning, PostgreSQL migration execution, or multi-replica metrics behavior. Those require the full Compose / PostgreSQL environment.
