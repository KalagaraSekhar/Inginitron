from __future__ import annotations

import ast
from pathlib import Path

from .models import CallEdge, ImportEdge, RepositoryAnalysis, Symbol

IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
    "node_modules", "dist", "build", ".devpilot", ".next",
    "coverage", ".mypy_cache", ".ruff_cache",
}
MAX_FILE_BYTES = 500_000


def _inside_root(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _module_name(relative_path: Path) -> str:
    parts = list(relative_path.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _resolve_import(module: str, current_module: str, level: int, is_package: bool) -> str:
    if level == 0:
        return module
    current_parts = current_module.split(".") if current_module else []
    if not is_package and current_parts:
        current_parts.pop()
    remove = max(level - 1, 0)
    if remove:
        current_parts = current_parts[: max(0, len(current_parts) - remove)]
    if module:
        current_parts.extend(module.split("."))
    return ".".join(part for part in current_parts if part)


class _FileVisitor(ast.NodeVisitor):
    def __init__(self, file_path: str, module: str, is_package: bool):
        self.file_path = file_path
        self.module = module
        self.is_package = is_package
        self.imports: list[ImportEdge] = []
        self.calls: list[CallEdge] = []
        self.symbols: list[Symbol] = []
        self.scope: list[str] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(ImportEdge(self.file_path, alias.name, node.lineno, "import"))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        target = _resolve_import(node.module or "", self.module, node.level, self.is_package)
        self.imports.append(ImportEdge(self.file_path, target, node.lineno, "from-import"))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        qualified = ".".join([self.module, *self.scope, node.name]).strip(".")
        self.symbols.append(Symbol(node.name, qualified, "class", self.file_path,
                                   node.lineno, getattr(node, "end_lineno", node.lineno)))
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node) -> None:
        qualified = ".".join([self.module, *self.scope, node.name]).strip(".")
        self.symbols.append(Symbol(node.name, qualified, "method" if self.scope else "function",
                                   self.file_path, node.lineno,
                                   getattr(node, "end_lineno", node.lineno)))
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_Call(self, node: ast.Call) -> None:
        name = None
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
        if name:
            self.calls.append(CallEdge(
                self.file_path,
                ".".join([self.module, *self.scope]).strip(".") or "<module>",
                name,
                node.lineno,
            ))
        self.generic_visit(node)


def analyze_repository(project_root: str | Path) -> RepositoryAnalysis:
    """Analyze Python source statically. Does not execute project code."""
    root = Path(project_root).resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError("project_root must be an existing directory")

    result = RepositoryAnalysis(root=str(root))
    module_to_file: dict[str, str] = {}

    candidates = []
    for path in root.rglob("*.py"):
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if any(part in IGNORED_DIRS for part in relative.parts):
            continue
        if path.is_symlink() or not _inside_root(root, path):
            result.skipped_files.append(relative.as_posix())
            continue
        candidates.append(path)

    for path in sorted(candidates):
        relative = path.relative_to(root)
        rel = relative.as_posix()
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                result.skipped_files.append(rel)
                continue
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel)
            module = _module_name(relative)
            module_to_file[module] = rel
            visitor = _FileVisitor(rel, module, path.name == "__init__.py")
            visitor.visit(tree)
            result.files_analyzed.append(rel)
            result.imports.extend(visitor.imports)
            result.calls.extend(visitor.calls)
            result.symbols.extend(visitor.symbols)
        except (OSError, UnicodeError, SyntaxError) as exc:
            result.errors.append(f"{rel}: {type(exc).__name__}: {exc}")

    # Resolve only exact, statically discoverable local symbol names.
    by_name: dict[str, list[str]] = {}
    for symbol in result.symbols:
        by_name.setdefault(symbol.name, []).append(symbol.qualified_name)
    for edge in result.calls:
        matches = by_name.get(edge.target_name, [])
        if len(matches) == 1:
            edge.resolved_target = matches[0]
    return result
