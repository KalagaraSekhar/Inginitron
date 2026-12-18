"""Owner-scoped project lookup shared by the read-only project routes."""
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.projects.models import Project
from app.projects.workspaces import project_workspace


def owned_workspace(db: Session, user: User, project_id: str) -> Path:
    """Return the workspace of an active project, or 404 if the caller does not own it."""
    project = db.scalar(select(Project).where(
        Project.id == project_id, Project.user_id == user.id, Project.status == "active",
    ))
    if project is None:
        raise HTTPException(404, "Project not found.")
    workspace = project_workspace(str(user.id), str(project.workspace_key))
    if not workspace.is_dir() or next(workspace.iterdir(), None) is None:
        raise HTTPException(409, "This project has no files yet. Import a folder first.")
    return workspace
