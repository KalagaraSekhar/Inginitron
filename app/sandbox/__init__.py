"""Stable sandbox execution contract with explicit local/remote selection."""
from __future__ import annotations

import os
from pathlib import Path

from .runner import SandboxConfig, SandboxResult, run_pytest_sandbox as run_local_pytest_sandbox


def _backend() -> str:
    app_env = os.getenv("APP_ENV", os.getenv("ENVIRONMENT", "development")).strip().lower()
    configured = os.getenv("SANDBOX_BACKEND", "").strip().lower()
    if app_env in {"production", "prod"}:
        # Production is never allowed to execute untrusted code through the
        # Railway/API process Docker daemon, even if someone sets "local".
        return "remote" if configured == "remote" else "remote-required"
    return configured or "local"


def run_pytest_sandbox(
    project_root: str | Path,
    config: SandboxConfig | None = None,
) -> SandboxResult:
    backend = _backend()
    if backend == "local":
        return run_local_pytest_sandbox(project_root, config)
    if backend == "remote":
        from .remote_client import run_remote_pytest_sandbox
        return run_remote_pytest_sandbox(project_root, config)
    if backend == "remote-required":
        return SandboxResult(
            "unavailable", None, "", "", (),
            "Production requires SANDBOX_BACKEND=remote; local Docker execution is disabled.",
        )
    return SandboxResult(
        "error", None, "", "", (),
        "SANDBOX_BACKEND must be either 'local' or 'remote'.",
    )


__all__ = ["SandboxConfig", "SandboxResult", "run_pytest_sandbox"]
