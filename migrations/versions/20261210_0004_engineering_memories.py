"""Create persistent engineering memories.

Revision ID: 20261210_0004
Revises: 20261210_0003
"""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0004"
down_revision = "20261210_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "engineering_memories",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "user_id", sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "project_id", sa.String(length=36),
            sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True,
        ),
        sa.Column("scope_key", sa.String(length=36), nullable=False),
        sa.Column("memory_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="candidate"),
        sa.Column("dedupe_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "source_conversation_id", sa.String(length=36),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column(
            "superseded_by", sa.String(length=36),
            sa.ForeignKey("engineering_memories.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "memory_type IN ('architecture', 'convention', 'debugging', "
            "'patch_rationale', 'configuration', 'workflow', 'other')",
            name="ck_engineering_memories_type",
        ),
        sa.CheckConstraint(
            "status IN ('candidate', 'active', 'superseded', 'archived')",
            name="ck_engineering_memories_status",
        ),
        sa.CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="ck_engineering_memories_confidence",
        ),
        sa.UniqueConstraint(
            "user_id", "scope_key", "dedupe_hash",
            name="uq_engineering_memories_scope_hash",
        ),
    )
    op.create_index(
        "ix_engineering_memories_user_project_status",
        "engineering_memories", ["user_id", "project_id", "status"],
    )
    op.create_index(
        "ix_engineering_memories_user_type_status",
        "engineering_memories", ["user_id", "memory_type", "status"],
    )
    op.create_index(
        "ix_engineering_memories_updated",
        "engineering_memories", ["user_id", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_engineering_memories_updated", table_name="engineering_memories")
    op.drop_index("ix_engineering_memories_user_type_status", table_name="engineering_memories")
    op.drop_index("ix_engineering_memories_user_project_status", table_name="engineering_memories")
    op.drop_table("engineering_memories")
