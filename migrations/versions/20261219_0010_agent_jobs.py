"""Add durable agent jobs and pending patch proposals.

Revision ID: 20261219_0010
Revises: 20261218_0009
"""
from alembic import op
import sqlalchemy as sa

revision = "20261219_0010"
down_revision = "20261218_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("worker_id", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_jobs_status_created", "agent_jobs", ["status", "created_at"])
    op.create_index("ix_agent_jobs_owner_created", "agent_jobs", ["user_id", "created_at"])

    op.create_table(
        "pending_patch_proposals",
        sa.Column("proposal_id", sa.String(length=100), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.String(length=100), nullable=False),
        sa.Column("workspace_key", sa.String(length=80), nullable=False),
        sa.Column("workspace_root", sa.Text(), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("original", sa.Text(), nullable=False),
        sa.Column("proposed", sa.Text(), nullable=False),
        sa.Column("diff", sa.Text(), nullable=False),
        sa.Column("issue", sa.Text(), nullable=False),
        sa.Column("target_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_pending_patch_owner_expiry", "pending_patch_proposals", ["user_id", "expires_at"])


def downgrade() -> None:
    op.drop_index("ix_pending_patch_owner_expiry", table_name="pending_patch_proposals")
    op.drop_table("pending_patch_proposals")
    op.drop_index("ix_agent_jobs_owner_created", table_name="agent_jobs")
    op.drop_index("ix_agent_jobs_status_created", table_name="agent_jobs")
    op.drop_table("agent_jobs")
