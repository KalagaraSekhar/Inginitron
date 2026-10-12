
from mcp_server.server import list_project_files


def test_list_project_files_returns_project_relative_paths():
    files = list_project_files()

    assert "app/devpilot.py" in files
    assert "mcp_server/server.py" in files
    assert all(not path.startswith("/") for path in files)


def test_list_project_files_excludes_backup_files():
    files = list_project_files()

    assert not any(
        path.endswith(".devpilot.bak")
        for path in files
    )


def test_list_project_files_excludes_local_state():
    files = list_project_files()

    assert not any(
        part in {
            ".venv",
            ".git",
            ".devpilot",
            "__pycache__",
            ".pytest_cache",
        }
        for path in files
        for part in path.split("/")
    )
