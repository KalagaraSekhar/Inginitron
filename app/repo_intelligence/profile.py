"""One read-only pass over a project: what it contains, how it is built and where it is complex.

Only facts read from source text are returned. Nothing is executed, secret files are never
opened, and settings are reported by name, never by value.
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import re
import tokenize
import tomllib
from collections import defaultdict
from pathlib import Path

from app.quality_intelligence.common import complexity, parse_python
from app.quality_intelligence.quality import analyze_code_quality
from app.quality_intelligence.security import scan_security_patterns

from .analyzer import IGNORED_DIRS, analyze_repository
from .dependency_graph import build_dependency_graph

MAX_FILES = 5000
MAX_TEXT_BYTES = 2_000_000
MAX_ROWS = 400
_SKIPPED_DIRS = IGNORED_DIRS | {"target", ".dart_tool", ".gradle", ".idea", ".vscode", "Pods"}
_SECRET_NAME = re.compile(r"^\.env(?!\.(example|sample|template)$)|\.(pem|key|pfx|p12|keystore|jks)$|^id_(rsa|ed25519)$", re.I)
_ENV_TEMPLATE = re.compile(r"^\.?env\.(example|sample|template)$", re.I)
_CODE = re.compile(r"\.(py|[cm]?[jt]sx?|vue|svelte|java|kt|go|rs|rb|php|cs|c|h|cpp|hpp|swift|dart|css|scss|html|sh|ps1|sql)$", re.I)
_SCRIPT = re.compile(r"\.([cm]?[jt]sx?|vue|svelte)$", re.I)
_NOTE = re.compile(r"(?:#|//|/\*|<!--|--)\s*(TODO|FIXME|HACK|XXX)\b[:\s-]*(.{0,160})")
_JS_SETTING = re.compile(r"\b(?:process\.env|import\.meta\.env)\.([A-Z][A-Z0-9_]*)")
_CONTAINER = re.compile(r"(^|[./-])dockerfile$|^(docker-)?compose.*\.ya?ml$", re.I)
_VITE_BUILT_IN = {"DEV", "PROD", "MODE", "SSR", "BASE_URL"}
_FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
_HTTP = {"get", "post", "put", "patch", "delete", "websocket"}

# Package name -> (name people know it by, what it does in the project).
_KNOWN = {
    "fastapi": ("FastAPI", "framework"), "flask": ("Flask", "framework"), "django": ("Django", "framework"),
    "starlette": ("Starlette", "framework"), "express": ("Express", "framework"), "@nestjs/core": ("NestJS", "framework"),
    "react": ("React", "framework"), "next": ("Next.js", "framework"), "vue": ("Vue", "framework"),
    "svelte": ("Svelte", "framework"), "@angular/core": ("Angular", "framework"), "react-native": ("React Native", "framework"),
    "tauri": ("Tauri", "framework"), "@tauri-apps/api": ("Tauri", "framework"), "electron": ("Electron", "framework"),
    "streamlit": ("Streamlit", "framework"), "spring-boot": ("Spring Boot", "framework"),
    "sqlalchemy": ("SQLAlchemy", "data"), "alembic": ("Alembic", "data"), "psycopg": ("PostgreSQL", "data"),
    "psycopg2": ("PostgreSQL", "data"), "psycopg2-binary": ("PostgreSQL", "data"), "psycopg-binary": ("PostgreSQL", "data"),
    "asyncpg": ("PostgreSQL", "data"), "pg": ("PostgreSQL", "data"), "pgvector": ("pgvector", "data"), "mysqlclient": ("MySQL", "data"),
    "mysql2": ("MySQL", "data"), "pymongo": ("MongoDB", "data"), "mongoose": ("MongoDB", "data"), "redis": ("Redis", "data"),
    "prisma": ("Prisma", "data"), "chromadb": ("Chroma", "data"), "faiss-cpu": ("FAISS", "data"), "pandas": ("pandas", "data"),
    "ollama": ("Ollama", "ai"), "openai": ("OpenAI SDK", "ai"), "openai-agents": ("OpenAI Agents", "ai"),
    "google-genai": ("Gemini SDK", "ai"), "google-generativeai": ("Gemini SDK", "ai"), "anthropic": ("Anthropic SDK", "ai"),
    "@anthropic-ai/sdk": ("Anthropic SDK", "ai"), "langchain": ("LangChain", "ai"), "mcp": ("MCP", "ai"), "torch": ("PyTorch", "ai"),
    "tensorflow": ("TensorFlow", "ai"), "scikit-learn": ("scikit-learn", "ai"), "transformers": ("Transformers", "ai"),
    "sentence-transformers": ("Sentence Transformers", "ai"),
    "pytest": ("pytest", "tooling"), "vitest": ("Vitest", "tooling"), "jest": ("Jest", "tooling"), "playwright": ("Playwright", "tooling"),
    "@playwright/test": ("Playwright", "tooling"), "vite": ("Vite", "tooling"), "webpack": ("webpack", "tooling"),
    "typescript": ("TypeScript", "tooling"), "eslint": ("ESLint", "tooling"), "ruff": ("Ruff", "tooling"), "mypy": ("mypy", "tooling"),
    "tailwindcss": ("Tailwind CSS", "tooling"), "celery": ("Celery", "tooling"),
}


def _walk(root: Path):
    seen = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        folder = Path(current)
        dirs[:] = sorted(name for name in dirs if name not in _SKIPPED_DIRS and not (folder / name).is_symlink())
        for name in sorted(names):
            path = folder / name
            if _SECRET_NAME.search(name) or path.is_symlink():
                continue
            yield path
            seen += 1
            if seen >= MAX_FILES:
                return


def _text(data: bytes) -> str | None:
    """Decode a text file, or return None for a binary one. PowerShell saves UTF-16 by default."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    return None if b"\0" in data[:8192] else data.decode("utf-8-sig", errors="replace")


def _comments(text: str) -> dict[int, str]:
    """Real comments in Python source by line, so text inside strings isn't mistaken for one."""
    found: dict[int, str] = {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                found[token.start[0]] = token.string
    except (tokenize.TokenError, SyntaxError, ValueError):
        pass  # Keep the comments read before the fault.
    return found


def _package_names(name: str, text: str) -> list[str]:
    try:
        if re.fullmatch(r"requirements.*\.txt", name, re.I):
            found = (re.match(r"\s*([A-Za-z0-9][\w.-]*)", line) for line in text.splitlines())
            return [match.group(1).lower().replace("_", "-") for match in found if match]
        if name == "package.json":
            data = json.loads(text)
            return [package for group in ("dependencies", "devDependencies") for package in (data.get(group) or {})]
        if name == "pyproject.toml":
            data = tomllib.loads(text)
            declared = list((data.get("project") or {}).get("dependencies") or [])
            poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
            found = (re.match(r"[A-Za-z0-9][\w.-]*", str(item)) for item in [*declared, *poetry])
            return [match.group(0).lower().replace("_", "-") for match in found if match]
        if name == "Cargo.toml":
            return list(tomllib.loads(text).get("dependencies") or {})
    except (ValueError, TypeError, AttributeError, RecursionError):
        pass  # A manifest that can't be read only means fewer named technologies.
    return []


def _constant(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _called(node: ast.AST | None) -> str:
    """`a.b.C(...)` and `C(...)` both give `C`."""
    func = node.func if isinstance(node, ast.Call) else None
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def _is_environ(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr == "environ") or (isinstance(node, ast.Name) and node.id == "environ")


def _setting(node: ast.AST) -> tuple[str, bool] | None:
    """Return (name, has a default) when a node reads an environment variable."""
    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) and _is_environ(node.value):
        name = _constant(node.slice)
        return (name, False) if name else None
    if isinstance(node, ast.Call) and node.args:
        func = node.func
        reads = _called(node) == "getenv" or (isinstance(func, ast.Attribute) and func.attr == "get" and _is_environ(func.value))
        name = _constant(node.args[0]) if reads else None
        return (name, len(node.args) > 1 or bool(node.keywords)) if name else None
    return None


def _routes(function: ast.AST, prefixes: dict[str, str]):
    for decorator in function.decorator_list:
        if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
            continue
        owner, verb = decorator.func.value, decorator.func.attr
        path = _constant(decorator.args[0]) if decorator.args else None
        if path is None or (path and not path.startswith("/")) or not isinstance(owner, ast.Name):
            continue
        if verb in _HTTP and (path or owner.id in prefixes):
            methods = [verb.upper()]
        elif verb == "route":
            listed = next((item.value for item in decorator.keywords if item.arg == "methods"), None)
            methods = [value for item in getattr(listed, "elts", []) if (value := _constant(item))] or ["GET"]
        else:
            continue
        for method in methods:
            yield method, prefixes.get(owner.id, "") + path


def _route_prefixes(tree: ast.Module, rel: str, surface: dict[str, list]) -> dict[str, str]:
    """Map router names to their address prefix, and note the web apps created along the way."""
    prefixes: dict[str, str] = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
            continue
        kind, name = _called(node.value), node.targets[0].id
        if kind in {"APIRouter", "Blueprint"}:
            given = (_constant(item.value) for item in node.value.keywords if item.arg in {"prefix", "url_prefix"})
            prefixes[name] = next(given, None) or ""
        elif kind in {"FastAPI", "Flask"}:
            surface["entry_points"].append({"name": f"{kind} app", "detail": name, "file": rel, "line": node.lineno})
    return prefixes


def _table(node: ast.ClassDef) -> dict | None:
    """Describe a SQLAlchemy or Django model, or return None for any other class."""
    def names_table(item: ast.AST) -> bool:
        return isinstance(item, ast.Assign) and any(getattr(target, "id", "") == "__tablename__" for target in item.targets)

    name = next((_constant(item.value) for item in node.body if names_table(item)), None)
    django = any(isinstance(base, ast.Attribute) and base.attr == "Model" and getattr(base.value, "id", "") == "models" for base in node.bases)
    if not name and not django:
        return None
    makers = [_called(item.value) for item in node.body if isinstance(item, (ast.Assign, ast.AnnAssign))]
    columns = sum(maker in {"mapped_column", "Column"} or (django and maker.endswith(("Field", "Key"))) for maker in makers)
    return {"name": name or node.name, "detail": f"{columns} column{'' if columns == 1 else 's'}"}


def _is_script_guard(node: ast.AST) -> bool:
    return isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and getattr(node.test.left, "id", "") == "__name__"


def _record_surface(tree: ast.Module, rel: str, surface: dict[str, list]) -> None:
    """Collect what one file offers: endpoints, tables, agent tools, settings and ways to run it."""
    prefixes = _route_prefixes(tree, rel, surface)
    for node in ast.walk(tree):
        place = {"file": rel, "line": getattr(node, "lineno", 1)}
        if isinstance(node, _FUNCTION):
            surface["routes"].extend({"name": path, "detail": method, **place} for method, path in _routes(node, prefixes))
            if any(_called(item) == "tool" for item in node.decorator_list):
                summary = (ast.get_docstring(node) or "").strip().split("\n")[0]
                surface["tools"].append({"name": node.name, "detail": summary[:160], **place})
        elif isinstance(node, ast.ClassDef):
            if table := _table(node):
                surface["tables"].append({**table, **place})
        elif _is_script_guard(node):
            surface["entry_points"].append({"name": rel, "detail": "Runs as a script", **place})
        elif setting := _setting(node):
            surface["settings"].append({"name": setting[0], "default": setting[1], **place})


def _public_functions(tree: ast.Module) -> list:
    """Functions and methods other code can call: not nested in a function, and not private."""
    found, pending = [], list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, _FUNCTION):
            if not node.name.startswith("_"):
                found.append(node)
        else:
            pending.extend(ast.iter_child_nodes(node))
    return found


def _is_typed(function) -> bool:
    arguments = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
    return all(item.annotation is not None for item in arguments if item.arg not in {"self", "cls"})


def _measure(tree: ast.Module) -> dict:
    scored = [(complexity(node), node.name, node.lineno) for node in ast.walk(tree) if isinstance(node, _FUNCTION)]
    score, symbol, line = max(scored, key=lambda item: item[0], default=(0, "", 0))
    public = _public_functions(tree)
    return {
        "functions": len(scored), "public": len(public),
        "documented": sum(ast.get_docstring(node) is not None for node in public),
        "typed": sum(_is_typed(node) for node in public),
        "complexity": score, "symbol": symbol, "line": line,
    }


class _TextFacts:
    """Facts that come from a file's text whatever its language."""

    def __init__(self, surface: dict[str, list]):
        self.surface = surface
        self.stack: dict[str, dict] = {}
        self.notes: list[dict] = []
        self.documented: set[str] = set()
        self.has_template = False

    def read(self, rel: str, name: str, text: str) -> None:
        self._technologies(rel, name, text)
        if _ENV_TEMPLATE.search(name):
            self.has_template = True
            self.documented.update(re.findall(r"^\s*#?\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=", text, re.M))
        if name == "package.json":
            self._scripts(rel, text)
        if _CODE.search(name):
            self._lines(rel, text, bool(_SCRIPT.search(name)))

    def _technologies(self, rel: str, name: str, text: str) -> None:
        for package in _package_names(name, text):
            if known := _KNOWN.get(package):
                self.stack.setdefault(known[0], {"name": known[0], "kind": known[1], "file": rel})
        if _CONTAINER.search(name):
            self.stack.setdefault("Docker", {"name": "Docker", "kind": "tooling", "file": rel})

    def _scripts(self, rel: str, text: str) -> None:
        try:
            scripts = (json.loads(text).get("scripts") or {}).items()
        except (ValueError, AttributeError, RecursionError):
            return
        self.surface["entry_points"].extend({"name": f"npm run {key}", "detail": str(value)[:160], "file": rel, "line": 1} for key, value in scripts)

    def _lines(self, rel: str, text: str, script: bool) -> None:
        lines = _comments(text) if rel.lower().endswith(".py") else dict(enumerate(text.splitlines(), 1))
        for number, line in lines.items():
            line = line[:600]
            if match := _NOTE.search(line):
                self.notes.append({"name": match.group(1), "detail": match.group(2).rstrip("*/-> ").strip(), "file": rel, "line": number})
            if script:
                found = (name for name in _JS_SETTING.findall(line) if name not in _VITE_BUILT_IN)
                self.surface["settings"].extend({"name": name, "default": False, "file": rel, "line": number} for name in found)


def _findings(root: str) -> list[dict]:
    results = (("quality", analyze_code_quality(root)), ("security", scan_security_patterns(root)))
    return [
        {"source": source, **{key: item[key] for key in ("severity", "rule", "file", "line")}}
        for source, result in results for item in result["findings"] if item["severity"] != "info"
    ]


def build_project_profile(project_root: str) -> dict:
    root = Path(project_root).resolve()
    files: dict[str, dict] = {}
    surface: dict[str, list] = {name: [] for name in ("routes", "tables", "tools", "settings", "entry_points")}
    facts = _TextFacts(surface)
    copies: dict[str, list[str]] = defaultdict(list)

    for path in _walk(root):
        rel = path.relative_to(root).as_posix()
        try:
            data = path.read_bytes() if path.stat().st_size <= MAX_TEXT_BYTES else None
        except OSError:
            continue
        text = None if data is None else _text(data)
        files[rel] = {"lines": None if text is None else len(text.splitlines())}
        if data and len(data) > 200:
            copies[hashlib.sha256(data).hexdigest()].append(rel)
        if text is not None:
            facts.read(rel, path.name, text)
    if "FastAPI" in facts.stack:
        facts.stack.pop("Starlette", None)  # FastAPI installs it, so pinned requirements list both.

    analysis = analyze_repository(root)
    for rel in analysis.files_analyzed:
        tree, _ = parse_python(root / rel, root)
        if tree is not None and rel in files:
            files[rel]["python"] = _measure(tree)
            _record_surface(tree, rel, surface)
    edges = build_dependency_graph(str(root))["edges"]

    return {
        "files": files,
        "imports": sorted({(edge["source_file"], edge["target_file"]) for edge in edges}),
        "findings": _findings(str(root)),
        "stack": list(facts.stack.values()),
        "surface": {name: rows[:MAX_ROWS * 5] for name, rows in surface.items()},
        "documented_settings": sorted(facts.documented),
        "has_settings_template": facts.has_template,
        "notes": facts.notes[:MAX_ROWS],
        "duplicates": sorted((paths for paths in copies.values() if len(paths) > 1), key=len, reverse=True)[:MAX_ROWS],
        "truncated": len(files) >= MAX_FILES,
        "errors": analysis.errors,
    }
