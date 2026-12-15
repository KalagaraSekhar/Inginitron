from __future__ import annotations

import ast
from pathlib import Path

IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
    "node_modules", "dist", "build", ".devpilot", ".next",
    "coverage", ".mypy_cache", ".ruff_cache",
}
MAX_FILE_BYTES = 500_000


def python_files(project_root: str | Path) -> tuple[Path, list[Path]]:
    root = Path(project_root).resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError("project_root must be an existing directory")
    files = []
    for path in root.rglob("*.py"):
        relative = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in relative.parts):
            continue
        if path.is_symlink():
            continue
        try:
            path.resolve().relative_to(root)
            if path.stat().st_size <= MAX_FILE_BYTES:
                files.append(path)
        except (OSError, ValueError):
            continue
    return root, sorted(files)


def relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def parse_python(path: Path, root: Path):
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=relative(path, root)), None
    except (OSError, UnicodeError, SyntaxError) as exc:
        return None, f"{relative(path, root)}: {type(exc).__name__}: {exc}"


def function_nodes(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def complexity(node: ast.AST) -> int:
    """A transparent cyclomatic-complexity approximation, not a formal proof."""
    count = 1
    branch_nodes = (
        ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler,
        ast.With, ast.AsyncWith, ast.IfExp, ast.Assert,
    )
    for child in ast.walk(node):
        if isinstance(child, branch_nodes):
            count += 1
        elif isinstance(child, ast.BoolOp):
            count += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            count += 1 + len(child.ifs)
        elif isinstance(child, ast.Match):
            count += len(child.cases)
    return count
