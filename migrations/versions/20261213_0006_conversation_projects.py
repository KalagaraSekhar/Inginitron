"""Associate conversations with projects.

Revision ID: 20261213_0006
Revises: 20261213_0005
"""
from alembic import op
import sqlalchemy as sa

revision = "20261213_0006"
down_revision = "20261213_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("project_id", sa.String(length=36), nullable=True))
    op.create_foreign_key("fk_conversations_project_id_projects", "conversations", "projects", ["project_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_conversations_project_id", "conversations", ["project_id"])
    op.create_index("ix_conversations_user_project_updated", "conversations", ["user_id", "project_id", "updated_at"])


def downgrade() -> None:
    op.drop_index("ix_conversations_user_project_updated", table_name="conversations")
    op.drop_index("ix_conversations_project_id", table_name="conversations")
    op.drop_constraint("fk_conversations_project_id_projects", "conversations", type_="foreignkey")
    op.drop_column("conversations", "project_id")
