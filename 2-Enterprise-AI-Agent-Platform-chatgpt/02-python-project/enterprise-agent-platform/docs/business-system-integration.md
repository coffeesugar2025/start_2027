# Business system integration (Chapter 16)

This module is a tenant-scoped reference integration, not a production ERP connector.
It demonstrates REST contracts, authorization, SQLAlchemy transactions, idempotency,
conditional inventory reservation, audit events, and the transactional outbox.

## Endpoints

- `PUT /api/v1/business/inventory` — upsert a SKU balance (`business:inventory:write`).
- `GET /api/v1/business/inventory` — list tenant inventory (`business:inventory:read`).
- `POST /api/v1/business/orders` — reserve stock and create an order; requires `Idempotency-Key` and `business:order:create`.
- `GET /api/v1/business/orders` — list tenant orders (`business:order:read`).
- `GET /api/v1/business/outbox` — inspect integration events (`business:integration:read`).
- `POST /api/v1/business/outbox/{id}/ack` — mark published (`business:integration:admin`).

Order creation conditionally decrements inventory and inserts the order plus outbox event
in one database transaction. The conditional update prevents overselling under concurrent
writers. An idempotency replay returns the original order without reserving stock twice.

## Outbox delivery contract

MCP Tool Gateway also exposes tenant-scoped, read-only `read_inventory_item` and `read_sales_order` tools to the `business` capability; the tenant comes from trusted ToolContext, never model arguments.

A separate publisher should claim pending rows with `FOR UPDATE SKIP LOCKED`, publish to
the destination with the outbox ID as the downstream idempotency key, and mark published
only after acknowledgement. Delivery is at-least-once; consumers must deduplicate. The
sample acknowledgement endpoint is an operator/test hook, not a message broker publisher.

## Security and production notes

Tenant ID comes from the authenticated principal, never request JSON. Do not accept caller-
provided tenant IDs. Apply least-privilege role scopes, TLS, secret management, DB constraints,
connection pooling and per-system timeouts. Do not put credentials or full sensitive payloads
in audit/outbox records. External ERP/WMS/MES adapters should implement explicit allowlisted
operations and map external identities to internal tenant/principal identities.

## Local verification

```bash
pytest tests/test_business_integration.py -q
alembic upgrade head
```

SQLite tests validate service/API wiring, not PostgreSQL row-lock behavior. Run the full
PostgreSQL concurrency and outbox publisher tests against a real PostgreSQL service before
production rollout.
