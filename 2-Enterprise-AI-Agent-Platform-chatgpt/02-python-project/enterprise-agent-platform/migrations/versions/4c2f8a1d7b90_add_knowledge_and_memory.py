"""Add tenant-scoped knowledge chunks and incident memories.

Revision ID: 4c2f8a1d7b90
Revises: 9b8c2d4e6f10
"""
from alembic import op
import sqlalchemy as sa

revision = "4c2f8a1d7b90"
down_revision = "9b8c2d4e6f10"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(100), nullable=False),
        sa.Column("service_name", sa.String(200), nullable=True),
        sa.Column("document_id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_uri", sa.String(1000), nullable=True),
        sa.Column("embedding", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_tenant_id", "knowledge_chunks", ["tenant_id"])
    op.create_index("ix_knowledge_chunks_service_name", "knowledge_chunks", ["service_name"])
    op.create_index("ix_knowledge_tenant_service", "knowledge_chunks", ["tenant_id", "service_name"])
    op.create_index("ix_knowledge_document", "knowledge_chunks", ["document_id", "chunk_index"])

    op.create_table(
        "incident_memories",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(100), nullable=False),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("incident_runs.id"), nullable=False),
        sa.Column("service_name", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incident_memories_tenant_id", "incident_memories", ["tenant_id"])
    op.create_index("ix_incident_memories_run_id", "incident_memories", ["run_id"], unique=True)
    op.create_index("ix_incident_memories_service_name", "incident_memories", ["service_name"])
    op.create_index("ix_memory_tenant_service", "incident_memories", ["tenant_id", "service_name"])


def downgrade():
    op.drop_index("ix_memory_tenant_service", table_name="incident_memories")
    op.drop_index("ix_incident_memories_service_name", table_name="incident_memories")
    op.drop_index("ix_incident_memories_run_id", table_name="incident_memories")
    op.drop_index("ix_incident_memories_tenant_id", table_name="incident_memories")
    op.drop_table("incident_memories")
    op.drop_index("ix_knowledge_document", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_tenant_service", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_service_name", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_tenant_id", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
