
from pathlib import Path

from mcp.server import MCPServer

# Resolve the DevPilot project root from this file's location.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".devpilot",
    "node_modules",
    "dist",
    "build",
}

mcp = MCPServer(
    "DevPilot Repository Server",
    instructions=(
        "Read-only tools for inspecting the DevPilot project. "
        "Never modify project files."
    ),
)


@mcp.tool()
def list_project_files() -> list[str]:
    """List source and test files in the DevPilot project."""
    files: list[str] = []

    for path in PROJECT_ROOT.rglob("*"):
        if not path.is_file():
            continue

        relative_path = path.relative_to(PROJECT_ROOT)

        # Exclude files located inside ignored directories.
        if any(part in IGNORED_DIRS for part in relative_path.parts):
            continue
        if path.name.startswith(".env"):
            continue

        if path.name.endswith(".devpilot.bak"):
           continue

        files.append(relative_path.as_posix())

        # Bound the output so the tool cannot return an enormous listing.
        if len(files) >= 200:
            break

    return sorted(files)


if __name__ == "__main__":
    mcp.run()
