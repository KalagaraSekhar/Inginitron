from pathlib import Path
import pytest

pytest.importorskip("ollama")
from app import rag
from app.projects.execution_context import ProjectExecutionContext, use_execution_context


def context(root: Path, project: str):
    workspace = root / project
    workspace.mkdir()
    return ProjectExecutionContext("user-1", project, f"key-{project}", workspace)


def test_rag_index_paths_are_project_scoped(tmp_path):
    a = context(tmp_path, "a")
    b = context(tmp_path, "b")
    with use_execution_context(a):
        path_a = rag._index_path()
    with use_execution_context(b):
        path_b = rag._index_path()
    assert path_a == a.workspace_root / ".devpilot" / "rag_index.json"
    assert path_b == b.workspace_root / ".devpilot" / "rag_index.json"
    assert path_a != path_b
