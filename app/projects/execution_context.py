from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass
from pathlib import Path
from contextlib import contextmanager
from typing import Iterator


@dataclass(frozen=True, slots=True)
class ProjectExecutionContext:
    """Server-derived identity and workspace for one authenticated request."""
    user_id: str
    project_id: str
    workspace_key: str
    workspace_root: Path

    def __post_init__(self) -> None:
        root = Path(self.workspace_root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Project workspace must be an existing directory.")
        object.__setattr__(self, "workspace_root", root)


_CURRENT: ContextVar[ProjectExecutionContext | None] = ContextVar("devpilot_execution_context", default=None)


def get_execution_context() -> ProjectExecutionContext | None:
    return _CURRENT.get()


def get_execution_root(fallback: Path | None = None) -> Path:
    context = get_execution_context()
    if context is not None:
        return context.workspace_root
    if fallback is None:
        raise RuntimeError("No project execution context is active.")
    return Path(fallback).resolve()


@contextmanager
def use_execution_context(context: ProjectExecutionContext) -> Iterator[None]:
    token: Token = _CURRENT.set(context)
    try:
        yield
    finally:
        _CURRENT.reset(token)
