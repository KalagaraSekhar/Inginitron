from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Index, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth.database import Base


class PendingPatchProposal(Base):
    __tablename__ = "pending_patch_proposals"
    __table_args__ = (
        Index("ix_pending_patch_owner_expiry", "user_id", "expires_at"),
    )

    proposal_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False)
    workspace_key: Mapped[str] = mapped_column(String(80), nullable=False)
    workspace_root: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    original: Mapped[str] = mapped_column(Text, nullable=False)
    proposed: Mapped[str] = mapped_column(Text, nullable=False)
    diff: Mapped[str] = mapped_column(Text, nullable=False)
    issue: Mapped[str] = mapped_column(Text, nullable=False)
    target_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def store_pending_patch(db: Session, proposal_id: str, proposal: dict) -> None:
    expiry = datetime.fromtimestamp(proposal["expires_at"], tz=timezone.utc)
    db.add(PendingPatchProposal(
        proposal_id=proposal_id,
        user_id=proposal["user_id"],
        project_id=proposal["project_id"],
        session_id=proposal["session_id"],
        workspace_key=proposal["workspace_key"],
        workspace_root=proposal["workspace_root"],
        file_path=proposal["file_path"],
        original=proposal["original"],
        proposed=proposal["proposed"],
        diff=proposal["diff"],
        issue=proposal["issue"],
        target_hash=proposal["target_hash"],
        expires_at=expiry,
    ))
    db.commit()


def take_pending_patch(
    db: Session, proposal_id: str, session_id: str, user_id: str,
    project_id: str, workspace_key: str,
) -> dict | None:
    row = db.execute(
        select(PendingPatchProposal)
        .where(
            PendingPatchProposal.proposal_id == proposal_id,
            PendingPatchProposal.session_id == session_id,
            PendingPatchProposal.user_id == user_id,
            PendingPatchProposal.project_id == project_id,
            PendingPatchProposal.workspace_key == workspace_key,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if row is None:
        db.rollback()
        return None
    proposal = {
        "file_path": row.file_path,
        "original": row.original,
        "proposed": row.proposed,
        "diff": row.diff,
        "session_id": row.session_id,
        "user_id": row.user_id,
        "project_id": row.project_id,
        "workspace_root": row.workspace_root,
        "workspace_key": row.workspace_key,
        "issue": row.issue,
        "target_hash": row.target_hash,
        "expires_at": row.expires_at.timestamp(),
    }
    db.delete(row)
    db.commit()
    return proposal


def cancel_pending_patch(
    db: Session, proposal_id: str, session_id: str, user_id: str,
    project_id: str, workspace_key: str,
) -> bool:
    row = db.execute(
        select(PendingPatchProposal)
        .where(
            PendingPatchProposal.proposal_id == proposal_id,
            PendingPatchProposal.session_id == session_id,
            PendingPatchProposal.user_id == user_id,
            PendingPatchProposal.project_id == project_id,
            PendingPatchProposal.workspace_key == workspace_key,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if row is None:
        db.rollback()
        return False
    db.delete(row)
    db.commit()
    return True
