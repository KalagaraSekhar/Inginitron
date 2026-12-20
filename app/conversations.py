from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.auth.database import Base, get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.projects.models import Project

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_project_scope(db: Session, user_id: str, project_id: str | None) -> None:
    if project_id is None:
        return
    project = db.query(Project.id).filter(
        Project.id == project_id,
        Project.user_id == user_id,
        Project.status == "active",
    ).one_or_none()
    if project is None:
        # Do not disclose whether another user's project exists.
        raise HTTPException(status_code=404, detail="Project not found.")


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("user_id", "session_id", name="uq_conversations_user_session"),
        Index("ix_conversations_user_updated", "user_id", "updated_at"),
        Index("ix_conversations_user_project_updated", "user_id", "project_id", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="New chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan",
        order_by="ConversationMessage.created_at",
    )


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        Index("ix_conversation_messages_conversation_created", "conversation_id", "created_at"),
        Index("ix_conversation_messages_agent_job_id", "agent_job_id"),
        UniqueConstraint("agent_job_id", "role", name="uq_conversation_messages_agent_job_role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_jobs.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class CreateConversationRequest(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=120)
    project_id: str | None = None


class RenameConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def _owned_conversation(
    db: Session, user_id: str, conversation_id: str, project_id: str | None = None,
    *, enforce_project_scope: bool = False,
) -> Conversation:
    query = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == user_id,
    )
    if enforce_project_scope:
        query = query.filter(Conversation.project_id == project_id)
    item = query.one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return item


def _summary(item: Conversation) -> dict:
    last = item.messages[-1] if item.messages else None
    preview = last.content if last else ""
    return {
        "id": item.id,
        "session_id": item.session_id,
        "project_id": item.project_id,
        "title": item.title,
        "preview": preview[:180],
        "updated_at": item.updated_at.isoformat(),
        "message_count": len(item.messages),
    }


@router.get("")
def list_conversations(
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_project_scope(db, user.id, project_id)
    items = (
        db.query(Conversation)
        .filter(Conversation.user_id == user.id, Conversation.project_id == project_id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [_summary(item) for item in items]


@router.post("", status_code=201)
def create_conversation(
    request: CreateConversationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    print("[DEBUG] CREATE CONVERSATION")
    print(f"[DEBUG] User ID: {user.id}")
    print(f"[DEBUG] Request project_id: {request.project_id!r}")
    print(f"[DEBUG] Request title: {request.title!r}")
    
    _validate_project_scope(db, user.id, request.project_id)
    item = Conversation(
        user_id=user.id,
        project_id=request.project_id,
        session_id=str(uuid4()),
        title=request.title.strip() or "New chat",
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    print(f"[DEBUG] Saved conversation ID: {item.id}")
    print(f"[DEBUG] Saved project_id: {item.project_id!r}")
    return _summary(item)


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: str,
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_project_scope(db, user.id, project_id)
    item = _owned_conversation(db, user.id, conversation_id, project_id, enforce_project_scope=True)
    return {
        **_summary(item),
        "messages": [
            {"role": message.role, "content": message.content, "created_at": message.created_at.isoformat()}
            for message in item.messages
        ],
    }


@router.patch("/{conversation_id}")
def rename_conversation(
    conversation_id: str,
    request: RenameConversationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = _owned_conversation(db, user.id, conversation_id)
    item.title = request.title.strip()
    item.updated_at = utc_now()
    db.commit()
    db.refresh(item)
    return {"id": item.id, "title": item.title, "project_id": item.project_id}


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = _owned_conversation(db, user.id, conversation_id)
    db.delete(item)
    db.commit()
    return None


def load_persisted_history(
    db: Session, user_id: str, session_id: str, project_id: str | None = None,
) -> list[dict[str, str]]:
    item = db.query(Conversation).filter(
        Conversation.user_id == user_id,
        Conversation.session_id == session_id,
        Conversation.project_id == project_id,
    ).one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation not found in this project.")
    return [{"role": m.role, "content": m.content} for m in item.messages[-40:]]


def persist_chat_turn(
    db: Session,
    user_id: str,
    session_id: str,
    user_message: str,
    assistant_reply: str,
    project_id: str | None = None,
    *,
    agent_job_id: str | None = None,
    commit: bool = True,
) -> None:
    item = db.query(Conversation).filter(
        Conversation.user_id == user_id,
        Conversation.session_id == session_id,
        Conversation.project_id == project_id,
    ).one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Conversation not found in this project.")

    if agent_job_id is not None:
        existing_roles = {
            role
            for (role,) in db.query(ConversationMessage.role).filter(
                ConversationMessage.agent_job_id == agent_job_id
            ).all()
        }
        if existing_roles == {"user", "assistant"}:
            return
        if existing_roles:
            raise RuntimeError("An incomplete chat turn already exists for this agent job.")

    if item.title == "New chat":
        title = " ".join(user_message.split())
        item.title = title[:117] + "..." if len(title) > 120 else title
    item.messages.append(
        ConversationMessage(role="user", content=user_message, agent_job_id=agent_job_id)
    )
    item.messages.append(
        ConversationMessage(role="assistant", content=assistant_reply, agent_job_id=agent_job_id)
    )
    item.updated_at = utc_now()
    if commit:
        db.commit()
    else:
        # Flush inside the caller's transaction so uniqueness/FK errors occur
        # before the job is marked successful; the caller controls the commit.
        db.flush()
