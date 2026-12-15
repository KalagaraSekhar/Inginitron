"""Read-only, owner-scoped project file listing for the workspace explorer."""
from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.projects.workspaces import project_workspace
from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.projects.models import Project

router = APIRouter(prefix="/api/projects", tags=["projects"])


_IGNORED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next",
    "dist", "build", "target", ".dart_tool", ".gradle",
    ".idea", ".vscode", "coverage", "Pods",
}
_IGNORED_FILES = {
    ".env", ".env.local", ".env.development", ".env.production",
    ".ds_store", "thumbs.db",
}
_MAX_ENTRIES = 5000


def _workspace_for(project: Project, user: User) -> Path:
    try:
        user_key = UUID(str(user.id))
        workspace_key = UUID(str(project.workspace_key))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Project workspace identity is invalid.") from exc

    root = Path(os.getenv("DEVPILOT_WORKSPACE_ROOT", "C:/DevPilotData/workspaces")).expanduser().resolve()
    workspace = (root / str(user_key) / str(workspace_key)).resolve()
    if not workspace.is_relative_to(root):
        raise HTTPException(status_code=400, detail="Invalid project workspace path.")
    return workspace


@router.get("/{project_id}/files")
def list_project_files(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.scalar(select(Project).where(
        Project.id == project_id,
        Project.user_id == user.id,
        Project.status == "active",
    ))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    workspace = project_workspace(
    str(user.id),
    str(project.workspace_key),
)
    if not workspace.exists():
        return {"project_id": project.id, "items": []}

    items: list[dict] = []
    for current, dirs, files in os.walk(workspace, followlinks=False):
        current_path = Path(current)
        dirs[:] = sorted(
            d for d in dirs
            if d not in _IGNORED_DIRS
            and not (current_path / d).is_symlink()
        )
        for directory in dirs:
            path = current_path / directory
            relative = path.relative_to(workspace).as_posix()
            items.append({"path": relative, "name": directory, "kind": "directory"})
            if len(items) >= _MAX_ENTRIES:
                return {"project_id": project.id, "items": items, "truncated": True}

        for filename in sorted(files):
            path = current_path / filename
            if filename.lower() in _IGNORED_FILES or path.is_symlink():
                continue
            relative = path.relative_to(workspace).as_posix()
            try:
                size = path.stat().st_size
            except OSError:
                continue
            items.append({"path": relative, "name": filename, "kind": "file", "size": size})
            if len(items) >= _MAX_ENTRIES:
                return {"project_id": project.id, "items": items, "truncated": True}

    items.sort(key=lambda item: (item["path"].casefold(), item["kind"]))
    return {"project_id": project.id, "items": items, "truncated": False}
