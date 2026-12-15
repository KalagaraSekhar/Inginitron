"""Create user-owned projects.
Revision ID: 20261210_0003
Revises: 20261208_0002
"""
from alembic import op
import sqlalchemy as sa
revision="20261210_0003"; down_revision="20261208_0002"; branch_labels=None; depends_on=None
def upgrade():
    op.create_table("projects",sa.Column("id",sa.String(36),primary_key=True),sa.Column("user_id",sa.String(36),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),sa.Column("name",sa.String(120),nullable=False),sa.Column("description",sa.Text(),nullable=True),sa.Column("workspace_key",sa.String(80),nullable=False,unique=True),sa.Column("status",sa.String(20),nullable=False,server_default="active"),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False),sa.UniqueConstraint("user_id","name",name="uq_projects_user_name"))
    op.create_index("ix_projects_user_id","projects",["user_id"]); op.create_index("ix_projects_user_updated","projects",["user_id","updated_at"])
def downgrade():
    op.drop_index("ix_projects_user_updated",table_name="projects"); op.drop_index("ix_projects_user_id",table_name="projects"); op.drop_table("projects")
