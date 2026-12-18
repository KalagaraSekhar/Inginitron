
"""Harden refresh session lifetime and rotation tracking."""

from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "20261218_0008"
down_revision = "20261216_0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "refresh_sessions",
        sa.Column("family_id", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "refresh_sessions",
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "refresh_sessions",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )

    connection = op.get_bind()
    sessions = sa.table(
        "refresh_sessions",
        sa.column("id", sa.String(length=36)),
        sa.column("expires_at", sa.DateTime(timezone=True)),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("family_id", sa.String(length=36)),
        sa.column("absolute_expires_at", sa.DateTime(timezone=True)),
        sa.column("last_seen_at", sa.DateTime(timezone=True)),
    )

    rows = connection.execute(
        sa.select(
            sessions.c.id,
            sessions.c.expires_at,
            sessions.c.created_at,
        )
    ).all()

    for row in rows:
        connection.execute(
            sessions.update()
            .where(sessions.c.id == row.id)
            .values(
                family_id=str(uuid4()),
                absolute_expires_at=row.expires_at,
                last_seen_at=row.created_at or row.expires_at,
            )
        )

    with op.batch_alter_table("refresh_sessions") as batch:
        batch.alter_column(
            "family_id",
            existing_type=sa.String(length=36),
            nullable=False,
        )
        batch.alter_column(
            "absolute_expires_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
        batch.alter_column(
            "last_seen_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )

    op.create_index(
        "ix_refresh_sessions_family_id",
        "refresh_sessions",
        ["family_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_refresh_sessions_family_id",
        table_name="refresh_sessions",
    )
    op.drop_column("refresh_sessions", "last_seen_at")
    op.drop_column("refresh_sessions", "absolute_expires_at")
    op.drop_column("refresh_sessions", "family_id")
