.PHONY: install test run migrate migration lint

install:
	uv sync --extra dev

test:
	uv run python -m pytest

run:
	uv run uvicorn app.main:app --reload

migrate:
	uv run alembic upgrade head

migration:
	uv run alembic revision --autogenerate -m "$(m)"

lint:
	uv run ruff check app tests migrations

.PHONY: docker-build compose-up compose-down k8s-validate
docker-build:
	docker build -t enterprise-agent-platform:local .

compose-up:
	docker compose up -d db
	docker compose run --rm migrate
	docker compose up -d api worker

compose-down:
	docker compose down

k8s-validate:
	kubectl apply --dry-run=client -f deploy/kubernetes/namespace.yaml
	kubectl apply --dry-run=client -f deploy/kubernetes/configmap.yaml

.PHONY: docker-build compose-up compose-down k8s-validate
docker-build:
	docker build -t enterprise-agent-platform:local .

compose-up:
	docker compose up -d db
	docker compose run --rm migrate
	docker compose up -d api worker

compose-down:
	docker compose down

k8s-validate:
	kubectl apply --dry-run=client -f deploy/kubernetes/namespace.yaml
	kubectl apply --dry-run=client -f deploy/kubernetes/configmap.yaml

.PHONY: docker-build compose-up compose-down k8s-validate
docker-build:
	docker build -t enterprise-agent-platform:local .

compose-up:
	docker compose up -d db
	docker compose run --rm migrate
	docker compose up -d api worker

compose-down:
	docker compose down

k8s-validate:
	kubectl apply --dry-run=client -f deploy/kubernetes/namespace.yaml
	kubectl apply --dry-run=client -f deploy/kubernetes/configmap.yaml

.PHONY: docker-build compose-up compose-down k8s-validate
docker-build:
	docker build -t enterprise-agent-platform:local .

compose-up:
	docker compose up -d db
	docker compose run --rm migrate
	docker compose up -d api worker

compose-down:
	docker compose down

k8s-validate:
	kubectl apply --dry-run=client -f deploy/kubernetes/namespace.yaml
	kubectl apply --dry-run=client -f deploy/kubernetes/configmap.yaml
