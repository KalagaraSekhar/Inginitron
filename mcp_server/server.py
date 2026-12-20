from pathlib import Path
import os

from mcp.server import MCPServer

DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(os.getenv("INGINITRON_WORKSPACE_ROOT", str(DEFAULT_PROJECT_ROOT))).expanduser().resolve(strict=True)

IGNORED_DIRS = {
    ".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".devpilot", "node_modules", "dist",
    "build", "target", ".next", "coverage", "backups",
}

mcp = MCPServer(
    "INGINITRON Project Workspace Server",
    instructions=(
        "Read-only tools for inspecting only the explicitly selected project workspace. "
        "Never modify project files or access paths outside that workspace."
    ),
)


@mcp.tool()
def list_project_files() -> list[str]:
    """List source and test files in the selected project workspace."""
    files: list[str] = []
    for current, dirs, filenames in os.walk(PROJECT_ROOT, topdown=True, followlinks=False):
        current_path = Path(current)
        dirs[:] = sorted(
            name for name in dirs
            if name not in IGNORED_DIRS
            and not (current_path / name).is_symlink()
        )
        for filename in sorted(filenames):
            if filename.startswith(".env"):
                continue
            if filename.endswith((".devpilot.bak", ".bak", ".backup", ".openai-backup", "~")):
                continue
            path = current_path / filename
            if path.is_symlink() or not path.is_file():
                continue
            try:
                files.append(path.relative_to(PROJECT_ROOT).as_posix())
            except ValueError:
                continue
    return sorted(files)


if __name__ == "__main__":
    mcp.run()
