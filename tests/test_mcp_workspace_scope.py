from types import SimpleNamespace

import pytest

from app import mcp_client
from app.projects import execution_context


def test_mcp_uses_active_project_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "owned-project"
    workspace.mkdir()
    context = SimpleNamespace(workspace_root=workspace)

    monkeypatch.setattr(execution_context, "get_execution_context", lambda: context)

    assert mcp_client._workspace_root() == workspace.resolve()


def test_mcp_fails_closed_when_active_workspace_is_missing(tmp_path, monkeypatch):
    missing_workspace = tmp_path / "missing-project"
    context = SimpleNamespace(workspace_root=missing_workspace)

    monkeypatch.setattr(execution_context, "get_execution_context", lambda: context)

    with pytest.raises(FileNotFoundError):
        mcp_client._workspace_root()
