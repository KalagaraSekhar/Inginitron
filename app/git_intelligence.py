"""Read-only Git intelligence for an authenticated DevPilot project workspace.

All Git invocations use fixed argument lists, never a shell, and never accept
arbitrary commands or paths from the caller. This module does not mutate Git
state: no checkout, fetch, commit, push, reset, or hook execution.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

MAX_DIFF_CHARS = 100_000
MAX_LOG_ENTRIES = 50
MAX_TIMEOUT_SECONDS = 15
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")


class GitIntelligenceError(RuntimeError):
    """A safe, user-displayable Git inspection error."""


def _git_env() -> dict[str, str]:
    # Do not inherit application secrets or user-supplied Git environment flags.
    env = {key: value for key, value in os.environ.items()
           if key in {"PATH", "SYSTEMROOT", "WINDIR", "HOME", "USERPROFILE", "TMP", "TEMP"}}
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_PAGER": "cat",
        "PAGER": "cat",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        # Disable optional external helpers even if a repository has local config.
        "GIT_CONFIG_COUNT": "2",
        "GIT_CONFIG_KEY_0": "core.fsmonitor",
        "GIT_CONFIG_VALUE_0": "false",
        "GIT_CONFIG_KEY_1": "core.hooksPath",
        "GIT_CONFIG_VALUE_1": os.devnull,
    })
    return env


def _run_git(root: Path, args: list[str], *, timeout: int = MAX_TIMEOUT_SECONDS) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", *args],
            cwd=str(root),
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=_git_env(),
        )
    except FileNotFoundError as exc:
        raise GitIntelligenceError("Git is not installed or is not available on the server PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitIntelligenceError("Git inspection exceeded its time limit.") from exc
    except OSError as exc:
        raise GitIntelligenceError("Git inspection could not be started.") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        if "not a git repository" in detail.lower():
            raise GitIntelligenceError("This project workspace is not a Git repository.")
        raise GitIntelligenceError("Git inspection failed. Verify the repository is valid and accessible.")
    return result.stdout


def _repository_root(workspace_root: str | Path) -> Path:
    try:
        root = Path(workspace_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise GitIntelligenceError(
            "Project workspace is unavailable."
        ) from exc

    if not root.is_dir():
        raise GitIntelligenceError(
            "Project workspace is not a directory."
        )

    # Require a Git metadata entry at the workspace root.
    # This prevents accidental discovery of a parent repository.
    git_metadata = root / ".git"

    if not git_metadata.exists():
        raise GitIntelligenceError(
            "This project workspace is not a Git repository."
        )

    reported = _run_git(
        root,
        ["rev-parse", "--show-toplevel"]
    ).strip()

    try:
        git_root = Path(reported).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise GitIntelligenceError(
            "Git repository root could not be verified."
        ) from exc

    if git_root != root:
        raise GitIntelligenceError(
            "Git commands are only permitted at the project workspace root."
        )

    return root


def get_git_status(workspace_root: str | Path) -> dict[str, Any]:
    root = _repository_root(workspace_root)
    branch = _run_git(root, ["branch", "--show-current"]).strip() or None
    raw = _run_git(root, ["status", "--porcelain=v1", "--untracked-files=normal"])
    files: list[dict[str, str]] = []
    for line in raw.splitlines():
        if len(line) < 4:
            continue
        files.append({"index_status": line[0], "worktree_status": line[1], "path": line[3:]})
    return {"branch": branch, "clean": not files, "changed_file_count": len(files), "files": files}


def get_git_branches(workspace_root: str | Path) -> dict[str, Any]:
    root = _repository_root(workspace_root)
    current = _run_git(root, ["branch", "--show-current"]).strip() or None
    raw = _run_git(root, ["for-each-ref", "--format=%(refname:short)", "refs/heads"])
    branches = [line.strip() for line in raw.splitlines() if line.strip()]
    return {"current": current, "branches": branches}


def get_git_commits(workspace_root: str | Path, limit: int = 20) -> dict[str, Any]:
    if not 1 <= limit <= MAX_LOG_ENTRIES:
        raise GitIntelligenceError(f"Commit limit must be between 1 and {MAX_LOG_ENTRIES}.")
    root = _repository_root(workspace_root)
    raw = _run_git(root, ["log", f"-n{limit}", "--date=iso-strict",
                          "--format=%H%x1f%h%x1f%an%x1f%aI%x1f%s"])
    commits = []
    for line in raw.splitlines():
        parts = line.split("\x1f", 4)
        if len(parts) == 5:
            commits.append({"hash": parts[0], "short_hash": parts[1],
                            "author": parts[2], "date": parts[3], "subject": parts[4]})
    return {"commits": commits, "count": len(commits)}


def get_git_diff(workspace_root: str | Path, *, staged: bool = False) -> dict[str, Any]:
    root = _repository_root(workspace_root)
    args = ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--"]
    if staged:
        args = ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--no-color", "--"]
    diff = _run_git(root, args, timeout=MAX_TIMEOUT_SECONDS)
    truncated = len(diff) > MAX_DIFF_CHARS
    if truncated:
        diff = diff[:MAX_DIFF_CHARS]
    return {"staged": staged, "diff": diff, "truncated": truncated,
            "max_chars": MAX_DIFF_CHARS}


def validate_branch_name(branch: str) -> str:
    """Validation helper for future branch-scoped read operations; no command runs."""
    if not _BRANCH_RE.fullmatch(branch) or ".." in branch or branch.endswith(("/", ".")):
        raise GitIntelligenceError("Invalid branch name.")
    return branch
