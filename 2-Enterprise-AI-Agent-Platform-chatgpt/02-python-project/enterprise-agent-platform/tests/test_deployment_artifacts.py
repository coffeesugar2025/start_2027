from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_container_image_uses_non_root_runtime_and_healthcheck():
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "FROM python:${PYTHON_VERSION}-slim AS builder" in dockerfile
    assert "USER 10001:10001" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "COPY --from=builder" in dockerfile


def test_compose_runs_migrations_before_api_and_worker():
    compose = (ROOT / "docker-compose.yml").read_text()
    assert "  migrate:" in compose
    assert compose.count("service_completed_successfully") == 2
    assert 'command: ["alembic", "upgrade", "head"]' in compose
    assert "stop_grace_period: 60s" in compose


def test_kubernetes_has_separate_api_worker_and_migration_job():
    deploy = ROOT / "deploy" / "kubernetes"
    assert (deploy / "api-deployment.yaml").exists()
    assert (deploy / "worker-deployment.yaml").exists()
    job = (deploy / "migration-job.yaml").read_text()
    api = (deploy / "api-deployment.yaml").read_text()
    worker = (deploy / "worker-deployment.yaml").read_text()
    assert "kind: Job" in job and "alembic" in job
    assert "readinessProbe" in api
    assert "terminationGracePeriodSeconds: 90" in worker
    assert "runAsNonRoot: true" in api and "allowPrivilegeEscalation: false" in worker
