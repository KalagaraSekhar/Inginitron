from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.git_intelligence import (
    GitIntelligenceError,
    get_git_branches,
    get_git_commits,
    get_git_diff,
    get_git_status,
    validate_branch_name,
)


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True,
        text=True, encoding="utf-8",
    )
    return result.stdout


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "true")
    git(root, "config", "user.name", "DevPilot Test")
    git(root, "config", "user.email", "devpilot-test@example.invalid")
    (root / "README.md").write_text("initial\n", encoding="utf-8")
    git(root, "add", "README.md")
    git(root, "commit", "-qm", "initial commit")
    return root




def test_status_reports_clean_repository(repository: Path):
    result = get_git_status(repository)

    assert result["clean"] is True
    assert result["changed_file_count"] == 0
    assert result["branch"]


def test_branches_and_commit_history_are_read_only(repository: Path):
    git(repository, "branch", "feature/read-only")
    branches = get_git_branches(repository)
    commits = get_git_commits(repository)
    assert "feature/read-only" in branches["branches"]
    assert branches["current"] == git(repository, "branch", "--show-current").strip()
    assert commits["count"] == 1
    assert commits["commits"][0]["subject"] == "initial commit"


def test_diff_returns_unstaged_changes(repository: Path):
    (repository / "README.md").write_text("changed\n", encoding="utf-8")
    result = get_git_diff(repository)
    assert "-initial" in result["diff"]
    assert "+changed" in result["diff"]
    assert result["truncated"] is False


def test_staged_diff_returns_index_changes(repository: Path):
    (repository / "README.md").write_text("staged\n", encoding="utf-8")
    git(repository, "add", "README.md")
    result = get_git_diff(repository, staged=True)
    assert "+staged" in result["diff"]


def test_non_repository_is_rejected(tmp_path: Path):
    with pytest.raises(GitIntelligenceError, match="not a Git repository"):
        get_git_status(tmp_path)


def test_nested_repository_is_rejected(tmp_path: Path):
    parent = tmp_path / "parent"
    parent.mkdir()
    git(parent, "init", "-q")

    nested = parent / "nested"
    nested.mkdir()

    with pytest.raises(
        GitIntelligenceError,
        match="not a Git repository",
    ):
        get_git_status(nested)


def test_commit_limit_is_bounded(repository: Path):
    with pytest.raises(GitIntelligenceError, match="between 1 and"):
        get_git_commits(repository, limit=500)


@pytest.mark.parametrize("name", ["main", "feature/new-api", "release_1.0"])
def test_valid_branch_names(name: str):
    assert validate_branch_name(name) == name


@pytest.mark.parametrize("name", ["", "../main", "-c", "main..evil", "bad name", "main/"])
def test_invalid_branch_names_are_rejected(name: str):
    with pytest.raises(GitIntelligenceError):
        validate_branch_name(name)
