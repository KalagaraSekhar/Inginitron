"""Authenticated CRUD and lifecycle APIs for persistent engineering memories."""
from __future__ import annotations

from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.memory.retrieval import retrieve_memories
from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.memory.extraction import ALLOWED_MEMORY_TYPES
from app.memory.models import EngineeringMemory
from app.memory.validation import (
    MemoryValidationError,
    canonical_hash,
    normalize_content,
    validate_and_stage_candidate,
)
from app.projects.models import Project

router = APIRouter(prefix="/api/memories", tags=["engineering memories"])


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    memory_type: str
    content: str = Field(min_length=24, max_length=1200)
    confidence: float = Field(ge=0.50, le=1.0)
    evidence: dict[str, Any]
    source_conversation_id: str | None = None
    project_id: str | None = None


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str | None = Field(default=None, min_length=24, max_length=1200)
    memory_type: str | None = None
    confidence: float | None = Field(default=None, ge=0.50, le=1.0)


class SupersedeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    replacement_memory_id: str = Field(min_length=1, max_length=36)


def _owned_memory(db: Session, user_id: str, memory_id: str) -> EngineeringMemory:
    record = db.scalar(select(EngineeringMemory).where(
        EngineeringMemory.id == memory_id,
        EngineeringMemory.user_id == user_id,
    ))
    if record is None:
        raise HTTPException(status_code=404, detail="Memory not found.")
    return record


def _serialize(record: EngineeringMemory) -> dict[str, Any]:
    return {
        "id": record.id,
        "user_id": record.user_id,
        "project_id": record.project_id,
        "scope_key": record.scope_key,
        "memory_type": record.memory_type,
        "content": record.content,
        "evidence": record.evidence,
        "confidence": record.confidence,
        "status": record.status,
        "source_conversation_id": record.source_conversation_id,
        "superseded_by": record.superseded_by,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_memory(
    request: MemoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if request.memory_type not in ALLOWED_MEMORY_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported memory_type.")
    # Identity always comes from the authenticated principal, never the request body.
    candidate = type("Candidate", (), {
        "user_id": user.id,
        "project_id": request.project_id,
        "scope_key": request.project_id or "user",
        "memory_type": request.memory_type,
        "content": request.content,
        "confidence": request.confidence,
        "evidence": request.evidence,
        "source_conversation_id": request.source_conversation_id,
    })()
    try:
        result = validate_and_stage_candidate(db, candidate)
        if result.disposition in {"exact_duplicate", "near_duplicate"}:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"message": "A duplicate memory already exists in this scope.", "duplicate_of": result.duplicate_of, "disposition": result.disposition},
            )
        db.commit()
        record = db.scalar(select(EngineeringMemory).where(EngineeringMemory.id == result.memory_id, EngineeringMemory.user_id == user.id))
        return {"memory": _serialize(record), "disposition": result.disposition, "warnings": list(result.warnings)}
    except MemoryValidationError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A memory with the same content already exists in this scope.") from exc


@router.get("")
def list_memories(
    scope: Literal["user", "project"] = Query(default="user"),
    project_id: str | None = Query(default=None, min_length=1, max_length=36),
    memory_status: Literal["candidate", "active", "superseded", "archived"] | None = Query(default=None, alias="status"),
    memory_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if scope == "project" and not project_id:
        raise HTTPException(status_code=422, detail="project_id is required for project scope.")
    if scope == "user" and project_id:
        raise HTTPException(status_code=422, detail="Do not supply project_id for user scope.")
    query = select(EngineeringMemory).where(EngineeringMemory.user_id == user.id)
    if scope == "user":
        query = query.where(EngineeringMemory.project_id.is_(None))
    else:
        owned = db.scalar(select(Project.id).where(Project.id == project_id, Project.user_id == user.id, Project.status == "active"))
        if owned is None:
            raise HTTPException(status_code=404, detail="Project not found.")
        query = query.where(EngineeringMemory.project_id == project_id)
    if memory_status:
        query = query.where(EngineeringMemory.status == memory_status)
    if memory_type:
        if memory_type not in ALLOWED_MEMORY_TYPES:
            raise HTTPException(status_code=422, detail="Unsupported memory_type.")
        query = query.where(EngineeringMemory.memory_type == memory_type)
    records = db.scalars(query.order_by(EngineeringMemory.updated_at.desc()).offset(offset).limit(limit)).all()
    return {"items": [_serialize(item) for item in records], "limit": limit, "offset": offset}

@router.get("/search")
def search_memories(
    q: str = Query(min_length=1, max_length=2000),
    project_id: str | None = Query(default=None, min_length=1, max_length=36),
    top_k: int = Query(default=5, ge=1, le=20),
    include_candidates: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        results = retrieve_memories(
            db,
            user_id=user.id,
            query=q,
            project_id=project_id,
            top_k=top_k,
            include_candidates=include_candidates,
        )

        return {"items": results}

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except RuntimeError:
        raise HTTPException(
            status_code=503,
            detail="Memory embedding service unavailable.",
        ) from None

@router.get("/{memory_id}")
def get_memory(memory_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _serialize(_owned_memory(db, user.id, memory_id))


@router.patch("/{memory_id}")
def update_memory(
    memory_id: str,
    request: MemoryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    record = _owned_memory(db, user.id, memory_id)
    if record.status != "candidate":
        raise HTTPException(status_code=409, detail="Only candidate memories can be edited.")
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No changes supplied.")
    new_type = changes.get("memory_type", record.memory_type)
    if new_type not in ALLOWED_MEMORY_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported memory_type.")
    try:
        new_content = normalize_content(changes.get("content", record.content))
    except MemoryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    new_hash = canonical_hash(new_content)
    duplicate = db.scalar(select(EngineeringMemory).where(
        EngineeringMemory.user_id == user.id,
        EngineeringMemory.scope_key == record.scope_key,
        EngineeringMemory.dedupe_hash == new_hash,
        EngineeringMemory.id != record.id,
    ))
    if duplicate:
        raise HTTPException(status_code=409, detail={"message": "Another memory already has this content.", "duplicate_of": duplicate.id})
    record.content = new_content
    record.dedupe_hash = new_hash
    record.memory_type = new_type
    if "confidence" in changes:
        record.confidence = changes["confidence"]
    db.commit()
    db.refresh(record)
    return _serialize(record)


@router.post("/{memory_id}/promote")
def promote_memory(memory_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    record = _owned_memory(db, user.id, memory_id)
    if record.status != "candidate":
        raise HTTPException(status_code=409, detail="Only candidate memories can be promoted.")
    evidence = record.evidence if isinstance(record.evidence, dict) else {}
    validation = evidence.get("validation", {})
    if validation.get("review_required"):
        raise HTTPException(status_code=409, detail="This candidate requires review of a possible contradiction before promotion.")
    record.status = "active"
    db.commit()
    db.refresh(record)
    return _serialize(record)


@router.post("/{memory_id}/archive")
def archive_memory(memory_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    record = _owned_memory(db, user.id, memory_id)
    if record.status == "superseded":
        raise HTTPException(status_code=409, detail="A superseded memory cannot be archived through this endpoint.")
    if record.status == "archived":
        return _serialize(record)
    record.status = "archived"
    db.commit()
    db.refresh(record)
    return _serialize(record)


@router.post("/{memory_id}/supersede")
def supersede_memory(
    memory_id: str,
    request: SupersedeRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    old = _owned_memory(db, user.id, memory_id)
    replacement = _owned_memory(db, user.id, request.replacement_memory_id)
    if old.id == replacement.id:
        raise HTTPException(status_code=422, detail="A memory cannot supersede itself.")
    if old.status != "active":
        raise HTTPException(status_code=409, detail="Only active memories can be superseded.")
    if replacement.status != "candidate":
        raise HTTPException(status_code=409, detail="Replacement must be a candidate memory.")
    if old.scope_key != replacement.scope_key or old.project_id != replacement.project_id:
        raise HTTPException(status_code=409, detail="Replacement must belong to the same memory scope.")
    evidence = replacement.evidence if isinstance(replacement.evidence, dict) else {}
    if (evidence.get("validation") or {}).get("review_required"):
        raise HTTPException(status_code=409, detail="Replacement candidate requires review before superseding.")
    old.status = "superseded"
    old.superseded_by = replacement.id
    replacement.status = "active"
    db.commit()
    db.refresh(old)
    db.refresh(replacement)
    return {"superseded": _serialize(old), "active": _serialize(replacement)}
