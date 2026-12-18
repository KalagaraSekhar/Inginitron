"""Read-only analysis of one owned project.

These routes call the same static analyzers the agent uses, without a language
model in between, so clients receive exact findings instead of a paraphrase.
Nothing here executes or changes project code.
"""
import time

from app.sandbox.runner import run_pytest_sandbox
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.projects.access import owned_workspace
from app.projects.workspaces import safe_member
from app.quality_intelligence.quality import analyze_code_quality
from app.quality_intelligence.security import scan_security_patterns
from app.quality_intelligence.testing import analyze_test_mapping
from app.repo_intelligence import analyze_change_impact, build_dependency_graph
from app.repo_intelligence.profile import build_project_profile

router = APIRouter(prefix="/api/projects/{project_id}", tags=["analysis"])

MAX_PREVIEW_BYTES = 512 * 1024
_SECRET_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".keystore", ".jks")


@router.get("/analysis/dependencies")
def dependencies(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return build_dependency_graph(str(owned_workspace(db, user, project_id)))


@router.get("/analysis/impact")
def impact(project_id: str, target: str = Query(min_length=1, max_length=500), max_depth: int = Query(3, ge=1, le=8),
           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return analyze_change_impact(str(owned_workspace(db, user, project_id)), target, max_depth)


@router.get("/analysis/quality")
def quality(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return analyze_code_quality(str(owned_workspace(db, user, project_id)))


@router.get("/analysis/security")
def security(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return scan_security_patterns(str(owned_workspace(db, user, project_id)))


@router.get("/analysis/tests")
def test_mapping(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return analyze_test_mapping(str(owned_workspace(db, user, project_id)))


@router.get("/analysis/profile")
def profile(project_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Composition, structure and measurements for the whole project in one response."""
    return build_project_profile(str(owned_workspace(db, user, project_id)))


def _holds_secrets(name: str) -> bool:
    lowered = name.lower()
    return (lowered.startswith(".env") and lowered != ".env.example") or lowered.endswith(_SECRET_SUFFIXES)


@router.get("/files/content")
def file_content(project_id: str, path: str = Query(min_length=1, max_length=500),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Return one text file for preview. Secret files, links and binaries are refused."""
    workspace = owned_workspace(db, user, project_id)
    try:
        member = safe_member(path)
    except ValueError as exc:
        raise HTTPException(400, "That path cannot be opened.") from exc
    if _holds_secrets(member.name):
        raise HTTPException(403, "Files that usually hold secrets are not shown.")
    target = workspace.joinpath(*member.parts)
    if not target.resolve().is_relative_to(workspace.resolve()) or target.is_symlink() or not target.is_file():
        raise HTTPException(404, "File not found in this project.")
    size = target.stat().st_size
    if size > MAX_PREVIEW_BYTES:
        raise HTTPException(413, "This file is too large to preview (512 KB limit).")
    data = target.read_bytes()
    if b"\0" in data:
        raise HTTPException(415, "This is a binary file, so there is no text to preview.")
    return {"path": member.as_posix(), "size": size, "content": data.decode("utf-8", errors="replace")}

@router.post("/test-runs")
def run_project_tests(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Run pytest in the isolated Docker sandbox for one owned project."""
    workspace = owned_workspace(db, user, project_id)

    started = time.perf_counter()

    result = run_pytest_sandbox(workspace)

    duration = round(time.perf_counter() - started, 2)

    output_parts = [
        part.strip()
        for part in (result.stdout, result.stderr)
        if part and part.strip()
    ]

    return {
        "status": result.status,
        "message": result.message,
        "output": "\n\n".join(output_parts),
        "duration_seconds": duration,
    }