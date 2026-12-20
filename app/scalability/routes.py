from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.projects.models import Project
from app.scalability.jobs import AgentJob, enqueue_agent_chat

router = APIRouter(prefix="/api/agent-jobs", tags=["agent-jobs"])


class SubmitAgentChat(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: str = Field(min_length=1, max_length=100)
    project_id: str = Field(min_length=1, max_length=36)


@router.post("", status_code=202)
def submit_agent_chat(
    request: SubmitAgentChat,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    message = request.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Message cannot be empty.")
    project = db.scalar(select(Project.id).where(
        Project.id == request.project_id,
        Project.user_id == user.id,
        Project.status == "active",
    ))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        job = enqueue_agent_chat(
            db,
            str(user.id),
            str(request.project_id),
            message,
            request.session_id,
            idempotency_key=idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"job_id": job.id, "status": job.status}


@router.get("/{job_id}")
def get_agent_job(
    job_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    job = db.scalar(select(AgentJob).where(
        AgentJob.id == job_id,
        AgentJob.user_id == user.id,
    ))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    result = None
    if job.result:
        try:
            result = json.loads(job.result)
        except json.JSONDecodeError:
            result = {"reply": job.result}
    return {
        "job_id": job.id,
        "status": job.status,
        "result": result,
        "error_code": job.error_code,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }
