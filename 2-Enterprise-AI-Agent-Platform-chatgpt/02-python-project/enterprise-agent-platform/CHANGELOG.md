# Changelog

## 0.11.0 — 2026-12-01

- Add tenant-scoped inventory and sales-order integration reference APIs.
- Add conditional stock reservation to prevent overselling and idempotent order creation.
- Persist order-created integration events in a transactional outbox in the same DB transaction.
- Add role-gated business endpoints, audit records, Alembic migration, tests and integration guide.
- External ERP/WMS/MES adapters and broker delivery remain integration-specific follow-up work.

# Changelog

## 0.9.0 — 2026-12-01

- Add a deny-by-default Docker Python sandbox; execution remains disabled unless explicitly configured.
- Require SHA-256 digest-pinned runtime image before enabling sandbox execution.
- Add networkless, read-only-rootfs, non-root, dropped-capability, no-new-privileges container flags.
- Add CPU, memory, PID, execution-time, source-size and output-size limits.
- Add timeout cleanup via Docker cidfile and sandbox execution metrics/logging.
- Add sandbox security guide, configuration and focused tests; document real-container acceptance boundary.


## 0.8.0 — 2026-12-01

- Add W3C Trace Context parsing and propagation through durable async task envelopes.
- Replace request middleware with pure ASGI context middleware and return Request / Trace headers.
- Add structured context-aware JSON logs and sensitive-key redaction helper.
- Add low-cardinality Prometheus metrics registry with bounded Histogram buckets and `/metrics` endpoint.
- Instrument HTTP, Worker, Agent Graph, LLM, MCP, RAG and Memory execution boundaries.
- Add optional OpenTelemetry OTLP trace and metrics export with graceful fallback and shutdown flush.
- Add optional Collector, Prometheus, Tempo and Grafana Compose profile, starter dashboard and alert rules.
- Add Alembic migration `d2e7f9a1b3c5` for persisted request and trace context.
- Add project implementation tutorial and observability documentation.

## 0.7.0

- Runtime resource governance: task priority, global/tenant concurrency, deadline, token budget and usage/cost ledger.


## 0.10.0 - 2026-12-01

- Added multi-stage, non-root container image and Docker healthcheck.
- Split schema migration into a one-shot Compose service; API and Worker start only after migration success.
- Added Kubernetes templates for API, Worker, Service, migration Job, HPA, PDB, ConfigMap, Secret template and NetworkPolicy.
- Added GitHub Actions CI for Ruff, pytest and Docker build.
- Added deployment, release, rollback and operational runbook.
- External infrastructure and Kubernetes manifests remain templates requiring environment-specific validation.


## 0.10.0 - 2026-12-01

- Added multi-stage, non-root container image and Docker healthcheck.
- Split schema migration into a one-shot Compose service; API and Worker start only after migration success.
- Added Kubernetes templates for API, Worker, Service, migration Job, HPA, PDB, ConfigMap, Secret template and NetworkPolicy.
- Added GitHub Actions CI for Ruff, pytest and Docker build.
- Added deployment, release, rollback and operational runbook.
- External infrastructure and Kubernetes manifests remain templates requiring environment-specific validation.


## 0.10.0 - 2026-12-01

- Added multi-stage, non-root container image and Docker healthcheck.
- Split schema migration into a one-shot Compose service; API and Worker start only after migration success.
- Added Kubernetes templates for API, Worker, Service, migration Job, HPA, PDB, ConfigMap, Secret template and NetworkPolicy.
- Added GitHub Actions CI for Ruff, pytest and Docker build.
- Added deployment, release, rollback and operational runbook.
- External infrastructure and Kubernetes manifests remain templates requiring environment-specific validation.


## 0.10.0 - 2026-12-01

- Added multi-stage, non-root container image and Docker healthcheck.
- Split schema migration into a one-shot Compose service; API and Worker start only after migration success.
- Added Kubernetes templates for API, Worker, Service, migration Job, HPA, PDB, ConfigMap, Secret template and NetworkPolicy.
- Added GitHub Actions CI for Ruff, pytest and Docker build.
- Added deployment, release, rollback and operational runbook.
- External infrastructure and Kubernetes manifests remain templates requiring environment-specific validation.
