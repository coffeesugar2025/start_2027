"""Persist request and W3C trace context on durable AgentTask envelopes.

Revision ID: d2e7f9a1b3c5
Revises: c8f1a2d4e6b0
"""
from alembic import op
import sqlalchemy as sa

revision = "d2e7f9a1b3c5"
down_revision = "c8f1a2d4e6b0"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_tasks", sa.Column("request_id", sa.String(128), nullable=True))
    op.add_column("agent_tasks", sa.Column("traceparent", sa.String(55), nullable=True))


def downgrade():
    op.drop_column("agent_tasks", "traceparent")
    op.drop_column("agent_tasks", "request_id")
