from __future__ import annotations

import time
from threading import Lock

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.routes import router as auth_router
from app.auth.mfa_routes import router as mfa_router
from app.auth.database import get_db
from app.auth.dependencies import get_current_user, get_patch_auth_context
from app.auth.models import User
from app.conversations import router as conversations_router, load_persisted_history, persist_chat_turn
from app.projects.models import Project
from app.projects.workspaces import project_workspace
from app.projects.execution_context import ProjectExecutionContext, use_execution_context
from app.projects.tree_routes import router as project_tree_router
from app.projects.routes import router as projects_router
from app.memory.routes import router as memories_router
from app.patch_proposals import prepare_patch_data, apply_approved_patch_data, cancel_patch_data
from app.agents.routes import router as agents_router
from app.projects.analysis_routes import router as analysis_router
from app.git_intelligence import (
    GitIntelligenceError, get_git_status, get_git_branches,
    get_git_commits, get_git_diff,
)
from app.devpilot import run_agent

try:
    from app.agents.trace import record_agent_trace
except ImportError:
    from agents.trace import record_agent_trace

app = FastAPI(title="DevPilot Desktop API", version="1.2.0")
app.include_router(auth_router)
app.include_router(mfa_router)
app.include_router(conversations_router)
app.include_router(projects_router)
app.include_router(memories_router)
app.include_router(project_tree_router)
app.include_router(agents_router)
app.include_router(analysis_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "tauri://localhost", "http://tauri.localhost"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: str = Field(min_length=1, max_length=100)
    project_id: str = Field(min_length=1, max_length=36)


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    specialists: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)


class PatchProposalRequest(BaseModel):
    file_path: str = Field(min_length=1, max_length=500)
    issue: str = Field(min_length=1, max_length=4000)
    session_id: str = Field(min_length=1, max_length=100)
    project_id: str = Field(min_length=1, max_length=36)


class PatchApprovalRequest(BaseModel):
    proposal_id: str = Field(min_length=20, max_length=200)
    session_id: str = Field(min_length=1, max_length=100)
    project_id: str = Field(min_length=1, max_length=36)


_sessions: dict[tuple[str, str, str], list[dict[str, str]]] = {}
_sessions_lock = Lock()
_agent_lock = Lock()


def _execution_context(db: Session, user: User, project_id: str) -> ProjectExecutionContext:
    project = db.scalar(select(Project).where(
        Project.id == project_id,
        Project.user_id == user.id,
        Project.status == "active",
    ))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        workspace = project_workspace(str(user.id), str(project.workspace_key))
        workspace.mkdir(parents=True, exist_ok=True)
        return ProjectExecutionContext(
            user_id=str(user.id),
            project_id=str(project.id),
            workspace_key=str(project.workspace_key),
            workspace_root=workspace,
        )
    except HTTPException:
        raise
    except (OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail="Project workspace is unavailable.") from exc


@app.get("/health")
def health():
    return {"status": "ok", "service": "DevPilot Desktop API"}


def _git_workspace(db: Session, user: User, project_id: str):
    """Resolve Git access only through the authenticated project ownership check."""
    return _execution_context(db, user, project_id).workspace_root


def _git_error_to_http(exc: GitIntelligenceError):
    message = str(exc)
    status = 503 if "not installed" in message.lower() else 409 if "not a git repository" in message.lower() else 400
    raise HTTPException(status_code=status, detail=message) from exc


@app.get("/api/projects/{project_id}/git/status")
def git_status(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    root = _git_workspace(db, user, project_id)
    try:
        return get_git_status(root)
    except GitIntelligenceError as exc:
        _git_error_to_http(exc)


@app.get("/api/projects/{project_id}/git/branches")
def git_branches(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    root = _git_workspace(db, user, project_id)
    try:
        return get_git_branches(root)
    except GitIntelligenceError as exc:
        _git_error_to_http(exc)


@app.get("/api/projects/{project_id}/git/commits")
def git_commits(project_id: str, limit: int = 20, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    root = _git_workspace(db, user, project_id)
    try:
        return get_git_commits(root, limit=limit)
    except GitIntelligenceError as exc:
        _git_error_to_http(exc)


@app.get("/api/projects/{project_id}/git/diff")
def git_diff(project_id: str, staged: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    root = _git_workspace(db, user, project_id)
    try:
        return get_git_diff(root, staged=staged)
    except GitIntelligenceError as exc:
        _git_error_to_http(exc)


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    message = request.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    context = _execution_context(db, user, request.project_id)
    session_key = (str(user.id), context.project_id, request.session_id)
    request_started = time.perf_counter()
    with _agent_lock:
        print(f"[DEBUG] Agent lock acquired after {time.perf_counter() - request_started:.2f}s", flush=True)
        with _sessions_lock:
            history = list(_sessions.get(session_key, []))
        if not history:
            history = load_persisted_history(db, user.id, request.session_id, project_id=context.project_id)
        history.append({"role": "user", "content": message})
        try:
            with record_agent_trace() as agent_trace:
                with use_execution_context(context):
                    reply = run_agent(
                        history,
                        execution_context=context,
                    )
        except Exception:
            raise HTTPException(status_code=500, detail="DevPilot could not process this request. Check the server logs.") from None
        if not isinstance(reply, str):
            reply = str(reply)
        persist_chat_turn(db, user.id, request.session_id, message, reply, project_id=context.project_id)
        updated = history + [{"role": "assistant", "content": reply}]
        with _sessions_lock:
            _sessions[session_key] = updated[-40:]
    return ChatResponse(
        reply=reply,
        session_id=request.session_id,
        specialists=agent_trace.specialists,
        tools=agent_trace.tools,
    )


@app.post("/api/patch/propose")
def propose_patch(
    request: PatchProposalRequest,
    auth: tuple[Session, User] = Depends(get_patch_auth_context),
):
    db, user = auth
    context = _execution_context(db, user, request.project_id)

    try:
        with use_execution_context(context):
            return prepare_patch_data(
                request.file_path,
                request.issue.strip(),
                request.session_id,
                user_id=str(user.id),
                execution_context=context,
            )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not prepare patch.",
        ) from None


@app.post("/api/patch/approve")
def approve_patch(
    request: PatchApprovalRequest,
    auth: tuple[Session, User] = Depends(get_patch_auth_context),
):
    db, user = auth
    context = _execution_context(db, user, request.project_id)

    try:
        with _agent_lock, use_execution_context(context):
            result = apply_approved_patch_data(
                request.proposal_id,
                request.session_id,
                user_id=str(user.id),
                execution_context=context,
            )

        return {"status": "completed", "message": result}

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/patch/cancel")
def cancel_patch(
    request: PatchApprovalRequest,
    auth: tuple[Session, User] = Depends(get_patch_auth_context),
):
    db, user = auth
    context = _execution_context(db, user, request.project_id)

    cancelled = cancel_patch_data(
        request.proposal_id,
        request.session_id,
        user_id=str(user.id),
        execution_context=context,
    )

    if not cancelled:
        raise HTTPException(
            status_code=404,
            detail="Proposal not found or not authorized.",
        )

    return {"status": "cancelled", "message": "No files were changed."}