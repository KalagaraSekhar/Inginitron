from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EngineeringMemory(Base):
    """A user-owned engineering memory, optionally scoped to one project.

    New records are candidates. Activation and retrieval are intentionally
    implemented in later Phase 3.6B steps.
    """

    __tablename__ = "engineering_memories"
    __table_args__ = (
        CheckConstraint(
            "memory_type IN ('architecture', 'convention', 'debugging', "
            "'patch_rationale', 'configuration', 'workflow', 'other')",
            name="ck_engineering_memories_type",
        ),
        CheckConstraint(
            "status IN ('candidate', 'active', 'superseded', 'archived')",
            name="ck_engineering_memories_status",
        ),
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="ck_engineering_memories_confidence",
        ),
        UniqueConstraint(
            "user_id", "scope_key", "dedupe_hash",
            name="uq_engineering_memories_scope_hash",
        ),
        Index(
            "ix_engineering_memories_user_project_status",
            "user_id", "project_id", "status",
        ),
        Index(
            "ix_engineering_memories_user_type_status",
            "user_id", "memory_type", "status",
        ),
        Index("ix_engineering_memories_updated", "user_id", "updated_at"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # NULL means user-wide. A non-NULL value must belong to user_id;
    # the service layer will enforce that ownership before writes/reads.
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=True,
    )
    # "user" for user-wide records, otherwise the project UUID. This allows
    # a unique deduplication key even when project_id is NULL (PostgreSQL
    # treats NULL values as distinct in ordinary unique constraints).
    scope_key: Mapped[str] = mapped_column(String(36), nullable=False)
    memory_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="candidate"
    )
    dedupe_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_conversation_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    superseded_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("engineering_memories.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)

    embedding_model: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
