"""Add runtime priority, budgets, usage ledger and concurrency coordinator.

Revision ID: c8f1a2d4e6b0
Revises: b7d4e9a21c30
"""
from alembic import op
import sqlalchemy as sa
from datetime import datetime, timezone

revision = "c8f1a2d4e6b0"
down_revision = "b7d4e9a21c30"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_tasks", sa.Column("priority", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_tasks", sa.Column("token_budget", sa.Integer(), nullable=False, server_default="20000"))
    op.add_column("agent_tasks", sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_tasks", sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_tasks", sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_tasks", sa.Column("estimated_cost_usd", sa.Float(), nullable=True))
    op.add_column("agent_tasks", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("agent_tasks", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_agent_tasks_priority", "agent_tasks", ["priority"])

    op.create_table(
        "agent_usage_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("task_id", sa.String(36), sa.ForeignKey("agent_tasks.id"), nullable=False),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("incident_runs.id"), nullable=False),
        sa.Column("tenant_id", sa.String(100), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False, server_default="openai"),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_usage_records_task_id", "agent_usage_records", ["task_id"])
    op.create_index("ix_agent_usage_records_run_id", "agent_usage_records", ["run_id"])
    op.create_index("ix_agent_usage_records_tenant_id", "agent_usage_records", ["tenant_id"])
    op.create_index("ix_agent_usage_task_created", "agent_usage_records", ["task_id", "created_at"])
    op.create_index("ix_agent_usage_tenant_created", "agent_usage_records", ["tenant_id", "created_at"])

    op.create_table(
        "runtime_coordinators",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.bulk_insert(
        sa.table("runtime_coordinators", sa.column("id", sa.Integer()),
                 sa.column("updated_at", sa.DateTime(timezone=True))),
        [{"id": 1, "updated_at": datetime.now(timezone.utc)}],
    )


def downgrade():
    op.drop_table("runtime_coordinators")
    op.drop_index("ix_agent_usage_tenant_created", table_name="agent_usage_records")
    op.drop_index("ix_agent_usage_task_created", table_name="agent_usage_records")
    op.drop_index("ix_agent_usage_records_tenant_id", table_name="agent_usage_records")
    op.drop_index("ix_agent_usage_records_run_id", table_name="agent_usage_records")
    op.drop_index("ix_agent_usage_records_task_id", table_name="agent_usage_records")
    op.drop_table("agent_usage_records")
    op.drop_index("ix_agent_tasks_priority", table_name="agent_tasks")
    for column in ("finished_at", "started_at", "estimated_cost_usd", "total_tokens",
                   "output_tokens", "input_tokens", "token_budget", "priority"):
        op.drop_column("agent_tasks", column)
