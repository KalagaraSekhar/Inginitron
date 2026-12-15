
from pathlib import Path

from mcp.server import MCPServer
import os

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
    "target",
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

    for root, dirs, filenames in os.walk(
        PROJECT_ROOT,
        topdown=True,
        followlinks=False,
    ):
        # Prune ignored directories BEFORE os.walk descends into them.
        dirs[:] = sorted(
            dirname
            for dirname in dirs
            if dirname not in IGNORED_DIRS
            and not (Path(root) / dirname).is_symlink()
        )

        for filename in sorted(filenames):
            if filename.startswith(".env"):
                continue

            if filename.endswith((
                ".devpilot.bak",
                ".bak",
                ".backup",
                ".openai-backup",
                "~",
            )):
                continue

            file_path = Path(root) / filename

            # Do not include symbolic links.
            if file_path.is_symlink():
                continue

            relative_path = file_path.relative_to(
                PROJECT_ROOT
            ).as_posix()

            files.append(relative_path)

            # Bound the output.
            if len(files) >= 200:
                return sorted(files)

    return sorted(files)


if __name__ == "__main__":
    mcp.run()
