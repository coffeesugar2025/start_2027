# Deployment, Kubernetes and CI/CD (Chapter 15)

## Runtime topology

- `api`: stateless FastAPI HTTP tier; scale horizontally.
- `worker`: asynchronous AgentTask consumer; scale independently and preserve database lease/fencing semantics.
- `db`: PostgreSQL is an external managed dependency in Kubernetes. Do not deploy a single in-cluster database for production without an explicit HA/backup design.
- `migrate`: one-shot Alembic Job. Run it once per release, wait for success, then roll out API and Worker. Never let every API replica race to migrate at startup.

## Local Compose

```bash
cp .env.example .env
# Change APPROVAL_SIGNING_KEY and POSTGRES_PASSWORD for any shared environment.
docker compose build
docker compose up -d db
docker compose run --rm migrate
docker compose up -d api worker
# Optional observability stack
docker compose --profile observability up -d
```

Compose uses a one-shot migration service. API and Worker do not independently run Alembic at boot. `stop_grace_period` allows processes to shut down, but verify the worker's actual in-flight cancellation behavior before claiming graceful task completion.

## Build and run image

```bash
docker build -t enterprise-agent-platform:local .
docker run --rm -p 8000:8000 --env-file .env enterprise-agent-platform:local
```

The image uses a build stage, a slim runtime stage, a non-root UID, and a read-only-root-filesystem-compatible layout. In Kubernetes, `/tmp` and `/srv/app/data` are mounted as bounded `emptyDir` volumes. If the application writes additional paths, add explicit writable mounts rather than disabling read-only root FS.

## Kubernetes deployment (template)

1. Create namespace and config: `kubectl apply -f deploy/kubernetes/namespace.yaml -f deploy/kubernetes/configmap.yaml`.
2. Create Secret from a secret manager; `secret.example.yaml` is a template only and must not be applied with placeholder values.
3. Set the image in migration/API/Worker manifests to an immutable digest, not `REPLACE_TAG` in production.
4. Run migration Job and wait: `kubectl apply -f deploy/kubernetes/migration-job.yaml && kubectl -n agent-platform wait --for=condition=complete job/agent-platform-migrate --timeout=5m`.
5. Apply API, Service, Worker, HPA, PDB, and NetworkPolicy manifests.
6. Verify `/api/v1/health`, `/metrics`, Worker heartbeat/lease behavior, and database connectivity.

The manifests assume a pre-provisioned PostgreSQL service reachable through the Secret URL, an ingress controller if public access is needed, a metrics-server for HPA, and a CNI that enforces NetworkPolicy. The example ingress policy must be adapted to your actual ingress and database namespaces. The API health endpoint is used for startup/readiness/liveness in this baseline; split liveness from dependency readiness before production if database outages should not trigger restart storms.

## Release / rollback sequence

- Build once; scan and sign the image; deploy the same immutable digest in every environment.
- Apply backward-compatible database migrations first (expand/contract pattern).
- Roll out API; verify readiness and error rate; then roll out Worker.
- For rollback, revert application image first only if the schema remains backward compatible. Do not blindly downgrade production migrations.
- Use `kubectl rollout status deployment/agent-platform-api -n agent-platform` and `kubectl rollout undo` for application rollback.
- Worker shutdown must stop claiming new tasks, finish or safely abandon its current lease, and rely on lease expiry/fencing for crash recovery. This behavior requires a real SIGTERM integration test against PostgreSQL before production sign-off.

## CI

`.github/workflows/ci.yml` runs Ruff and pytest on pushes and pull requests, then performs a Docker image build on non-PR events. Add dependency/image vulnerability scanning, SBOM generation, signing/attestation, registry push, environment approvals, and deployment promotion before treating this as a production CD pipeline.

## Operational checklist

- [ ] Registry image pinned by digest and vulnerability scan reviewed
- [ ] Secrets injected from a secret manager; none committed to Git
- [ ] Database backups, restore drill, TLS and connection pool sizing configured
- [ ] Migration Job completed before workload rollout
- [ ] API and Worker resource requests/limits tuned from load tests
- [ ] Worker SIGTERM, lease expiry, fencing and duplicate-side-effect tests passed on PostgreSQL
- [ ] HPA metrics-server and PodDisruptionBudget verified
- [ ] NetworkPolicy tested with the selected CNI
- [ ] Observability alerts, SLOs and rollback runbook tested
