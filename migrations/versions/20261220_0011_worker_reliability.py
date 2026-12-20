"""Add worker lease scheduling and idempotent chat persistence.

Revision ID: 20261220_0011
Revises: 20261219_0010
"""
from alembic import op
import sqlalchemy as sa

revision = "20261220_0011"
down_revision = "20261219_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_jobs",
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "agent_jobs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "agent_jobs",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.execute("UPDATE agent_jobs SET available_at = created_at WHERE available_at IS NULL")
    op.alter_column(
        "agent_jobs",
        "available_at",
        nullable=False,
        server_default=sa.func.now(),
        existing_type=sa.DateTime(timezone=True),
    )
    op.create_index(
        "ix_agent_jobs_status_available_created",
        "agent_jobs",
        ["status", "available_at", "created_at"],
    )
    op.create_unique_constraint(
        "uq_agent_jobs_user_idempotency_key",
        "agent_jobs",
        ["user_id", "idempotency_key"],
    )

    op.add_column(
        "conversation_messages",
        sa.Column("agent_job_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        "fk_conversation_messages_agent_job_id_agent_jobs",
        "conversation_messages",
        "agent_jobs",
        ["agent_job_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_conversation_messages_agent_job_id",
        "conversation_messages",
        ["agent_job_id"],
    )
    op.create_unique_constraint(
        "uq_conversation_messages_agent_job_role",
        "conversation_messages",
        ["agent_job_id", "role"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_conversation_messages_agent_job_role",
        "conversation_messages",
        type_="unique",
    )
    op.drop_index(
        "ix_conversation_messages_agent_job_id",
        table_name="conversation_messages",
    )
    op.drop_constraint(
        "fk_conversation_messages_agent_job_id_agent_jobs",
        "conversation_messages",
        type_="foreignkey",
    )
    op.drop_column("conversation_messages", "agent_job_id")

    op.drop_constraint(
        "uq_agent_jobs_user_idempotency_key",
        "agent_jobs",
        type_="unique",
    )
    op.drop_index("ix_agent_jobs_status_available_created", table_name="agent_jobs")
    op.drop_column("agent_jobs", "idempotency_key")
    op.drop_column("agent_jobs", "heartbeat_at")
    op.drop_column("agent_jobs", "available_at")
