"""Add tenant-scoped business integration sample and transactional outbox.

Revision ID: e4a6c8d0f2b4
Revises: d2e7f9a1b3c5
"""
from alembic import op
import sqlalchemy as sa

revision = "e4a6c8d0f2b4"
down_revision = "d2e7f9a1b3c5"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("inventory_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(100), nullable=False),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("available_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "sku", name="uq_inventory_tenant_sku"))
    op.create_index("ix_inventory_items_tenant_id", "inventory_items", ["tenant_id"])
    op.create_table("sales_orders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(100), nullable=False),
        sa.Column("order_number", sa.String(40), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(200), nullable=False),
        sa.Column("customer_ref", sa.String(120), nullable=False),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="reserved"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_sales_order_tenant_idempotency"))
    op.create_index("ix_sales_orders_tenant_id", "sales_orders", ["tenant_id"])
    op.create_index("ix_sales_orders_tenant_created", "sales_orders", ["tenant_id", "created_at"])
    op.create_table("integration_outbox",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(100), nullable=False),
        sa.Column("aggregate_type", sa.String(80), nullable=False),
        sa.Column("aggregate_id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(120), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_integration_outbox_tenant_id", "integration_outbox", ["tenant_id"])
    op.create_index("ix_integration_outbox_aggregate_id", "integration_outbox", ["aggregate_id"])
    op.create_index("ix_integration_outbox_status", "integration_outbox", ["status"])
    op.create_index("ix_outbox_status_created", "integration_outbox", ["status", "created_at"])

def downgrade():
    op.drop_index("ix_outbox_status_created", table_name="integration_outbox")
    op.drop_index("ix_integration_outbox_status", table_name="integration_outbox")
    op.drop_index("ix_integration_outbox_aggregate_id", table_name="integration_outbox")
    op.drop_index("ix_integration_outbox_tenant_id", table_name="integration_outbox")
    op.drop_table("integration_outbox")
    op.drop_index("ix_sales_orders_tenant_created", table_name="sales_orders")
    op.drop_index("ix_sales_orders_tenant_id", table_name="sales_orders")
    op.drop_table("sales_orders")
    op.drop_index("ix_inventory_items_tenant_id", table_name="inventory_items")
    op.drop_table("inventory_items")
