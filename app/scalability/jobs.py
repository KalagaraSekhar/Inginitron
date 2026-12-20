from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4
import json
import os

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    func,
    Integer,
    String,
    Text,
    UniqueConstraint,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def retry_delay_seconds(attempts: int) -> int:
    """Bounded exponential backoff after a failed attempt."""
    base = max(1, int(os.getenv("JOB_RETRY_BASE_SECONDS", "5")))
    cap = max(base, int(os.getenv("JOB_RETRY_MAX_SECONDS", "300")))
    return min(cap, base * (2 ** max(0, attempts - 1)))


class AgentJob(Base):
    __tablename__ = "agent_jobs"
    __table_args__ = (
        Index("ix_agent_jobs_status_created", "status", "created_at"),
        Index("ix_agent_jobs_status_available_created", "status", "available_at", "created_at"),
        Index("ix_agent_jobs_owner_created", "user_id", "created_at"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_agent_jobs_user_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    worker_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def enqueue_agent_chat(
    db: Session,
    user_id: str,
    project_id: str,
    message: str,
    session_id: str,
    idempotency_key: str | None = None,
) -> AgentJob:
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("Idempotency-Key must contain between 1 and 128 characters.")

    payload = json.dumps(
        {"message": message, "session_id": session_id},
        separators=(",", ":"),
        ensure_ascii=False,
    )
    if idempotency_key:
        existing = db.scalar(
            select(AgentJob).where(
                AgentJob.user_id == user_id,
                AgentJob.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.payload != payload or existing.project_id != project_id:
                raise ValueError("Idempotency-Key was already used for a different request.")
            return existing

    job = AgentJob(
        user_id=user_id,
        project_id=project_id,
        job_type="agent_chat",
        status="queued",
        payload=payload,
        idempotency_key=idempotency_key,
        available_at=utc_now(),
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if not idempotency_key:
            raise
        existing = db.scalar(
            select(AgentJob).where(
                AgentJob.user_id == user_id,
                AgentJob.idempotency_key == idempotency_key,
            )
        )
        if existing is None:
            raise
        if existing.payload != payload or existing.project_id != project_id:
            raise ValueError("Idempotency-Key was already used for a different request.")
        return existing
    db.refresh(job)
    return job


def claim_next_job(db: Session, worker_id: str, lease_seconds: int = 900) -> AgentJob | None:
    if lease_seconds < 3:
        raise ValueError("lease_seconds must be at least 3.")

    now = utc_now()
    # Lock expired leases before changing their state. PostgreSQL workers skip
    # rows already being recovered by another worker.
    expired_jobs = db.scalars(
        select(AgentJob)
        .where(AgentJob.status == "running", AgentJob.lease_expires_at <= now)
        .with_for_update(skip_locked=True)
    ).all()
    for expired in expired_jobs:
        expired.worker_id = None
        expired.lease_expires_at = None
        expired.heartbeat_at = None
        expired.error_code = "worker_lease_expired"
        if expired.attempts < expired.max_attempts:
            expired.status = "queued"
            expired.available_at = now + timedelta(seconds=retry_delay_seconds(expired.attempts))
        else:
            expired.status = "failed"
            expired.finished_at = now

    job = db.execute(
        select(AgentJob)
        .where(
            AgentJob.status == "queued",
            AgentJob.attempts < AgentJob.max_attempts,
            AgentJob.available_at <= now,
        )
        .order_by(AgentJob.available_at, AgentJob.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    ).scalar_one_or_none()
    if job is None:
        db.commit()
        return None

    job.status = "running"
    job.worker_id = worker_id
    job.attempts += 1
    job.started_at = now
    job.heartbeat_at = now
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    db.commit()
    db.refresh(job)
    return job


def renew_job_lease(
    db: Session,
    job_id: str,
    worker_id: str,
    lease_seconds: int = 900,
    *,
    commit: bool = True,
) -> bool:
    if lease_seconds < 3:
        raise ValueError("lease_seconds must be at least 3.")
    now = utc_now()
    result = db.execute(
        update(AgentJob)
        .where(
            AgentJob.id == job_id,
            AgentJob.status == "running",
            AgentJob.worker_id == worker_id,
            AgentJob.lease_expires_at > now,
        )
        .values(
            heartbeat_at=now,
            lease_expires_at=now + timedelta(seconds=lease_seconds),
        )
        .execution_options(synchronize_session=False)
    )
    if commit:
        db.commit()
    return result.rowcount == 1


def complete_job(
    db: Session,
    job_id: str,
    worker_id: str,
    result: str,
    *,
    commit: bool = True,
) -> bool:
    now = utc_now()
    updated = db.execute(
        update(AgentJob)
        .where(
            AgentJob.id == job_id,
            AgentJob.status == "running",
            AgentJob.worker_id == worker_id,
            AgentJob.lease_expires_at > now,
        )
        .values(
            status="succeeded",
            result=result,
            finished_at=now,
            worker_id=None,
            lease_expires_at=None,
            heartbeat_at=None,
        )
        .execution_options(synchronize_session=False)
    )
    if commit:
        if updated.rowcount == 1:
            db.commit()
        else:
            db.rollback()
    return updated.rowcount == 1


def complete_job_with_chat_turn(
    db: Session,
    job_id: str,
    worker_id: str,
    result: str,
    *,
    user_id: str,
    project_id: str,
    session_id: str,
    user_message: str,
    assistant_reply: str,
) -> bool:
    """Persist both chat messages and job success in one DB transaction."""
    from app.conversations import persist_chat_turn

    try:
        persist_chat_turn(
            db,
            user_id,
            session_id,
            user_message,
            assistant_reply,
            project_id=project_id,
            agent_job_id=job_id,
            commit=False,
        )
        completed = complete_job(db, job_id, worker_id, result, commit=False)
        if not completed:
            db.rollback()
            return False
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def fail_job(
    db: Session,
    job_id: str,
    worker_id: str,
    error_code: str,
    retryable: bool = True,
) -> bool:
    now = utc_now()
    values: dict[str, object] = {
        "error_code": error_code[:80],
        "worker_id": None,
        "lease_expires_at": None,
        "heartbeat_at": None,
    }
    if retryable:
        values.update(
            status="queued",
            available_at=now + timedelta(seconds=retry_delay_seconds(1)),
        )
    else:
        values.update(status="failed", finished_at=now)

    # Attempts are incremented on claim. Backoff therefore uses the attempt
    # count already stored on the row rather than resetting the delay to 1.
    if retryable:
        job = db.scalar(select(AgentJob).where(AgentJob.id == job_id))
        if job is None or job.status != "running" or job.worker_id != worker_id:
            db.rollback()
            return False
        if job.attempts >= job.max_attempts:
            values.update(status="failed", finished_at=now)
        else:
            values["available_at"] = now + timedelta(seconds=retry_delay_seconds(job.attempts))

    updated = db.execute(
        update(AgentJob)
        .where(
            AgentJob.id == job_id,
            AgentJob.status == "running",
            AgentJob.worker_id == worker_id,
            AgentJob.lease_expires_at > now,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if updated.rowcount == 1:
        db.commit()
        return True
    db.rollback()
    return False
