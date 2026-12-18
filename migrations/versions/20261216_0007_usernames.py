"""Add usernames and optional full names to accounts.

Existing accounts get a username derived from the part of their email address
before the "@". They can change it later. No other account data is touched, and
refresh sessions stay valid.

Revision ID: 20261216_0007
Revises: 20261213_0006
"""
import re

from alembic import op
import sqlalchemy as sa

revision = "20261216_0007"
down_revision = "20261213_0006"
branch_labels = None
depends_on = None

MAX_LENGTH = 30


def _base_name(email: str) -> str:
    name = re.sub(r"[^a-z0-9_-]+", "-", email.partition("@")[0].lower()).strip("-_")
    if not name or not name[0].isalpha():
        name = f"user-{name}".rstrip("-")
    return name[:MAX_LENGTH] if len(name) >= 3 else f"{name}-user"


def _unique_name(base: str, taken: set[str]) -> str:
    name, number = base, 1
    while name in taken:
        number += 1
        suffix = f"-{number}"
        name = f"{base[:MAX_LENGTH - len(suffix)]}{suffix}"
    taken.add(name)
    return name


def upgrade() -> None:
    op.add_column("users", sa.Column("username", sa.String(length=MAX_LENGTH), nullable=True))
    op.add_column("users", sa.Column("full_name", sa.String(length=100), nullable=True))

    users = sa.table("users", sa.column("id", sa.String), sa.column("email", sa.String),
                     sa.column("username", sa.String), sa.column("created_at", sa.DateTime))
    connection = op.get_bind()
    taken: set[str] = set()
    rows = connection.execute(sa.select(users.c.id, users.c.email).order_by(users.c.created_at, users.c.id)).all()
    for user_id, email in rows:
        connection.execute(users.update().where(users.c.id == user_id)
                           .values(username=_unique_name(_base_name(email), taken)))

    op.create_index("ix_users_username", "users", ["username"], unique=True)
    with op.batch_alter_table("users") as batch:
        batch.alter_column("username", existing_type=sa.String(length=MAX_LENGTH), nullable=False)


def downgrade() -> None:
    op.drop_index("ix_users_username", table_name="users")
    op.drop_column("users", "full_name")
    op.drop_column("users", "username")
