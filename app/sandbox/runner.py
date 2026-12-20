"""Run a fixed pytest command in a disposable, resource-limited Docker container.

The runner never executes project code on the API host. It creates a sanitized,
temporary workspace snapshot, starts a uniquely named detached container, waits
for the daemon-side container, and explicitly kills/removes it on timeout.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from collections import deque
from typing import Iterator, Literal

DEFAULT_IMAGE = "devpilot-sandbox:py313-v2"
_MAX_OUTPUT_CHARS = 20_000
_MAX_SNAPSHOT_FILES = 5_000
_MAX_SNAPSHOT_BYTES = 250 * 1024 * 1024
_IGNORED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".tox", "dist", "build", ".next",
    ".aws", ".ssh", ".azure", ".kube", ".gnupg", ".docker",
}
_SECRET_NAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "id_rsa", "id_ed25519", "credentials", "secrets.json",
    ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".envrc",
}
_SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
_MEMORY_RE = re.compile(r"([1-9][0-9]*)m")
_CPU_RE = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")


@dataclass(frozen=True)
class SandboxConfig:
    image: str = DEFAULT_IMAGE
    timeout_seconds: int = 150
    memory_limit: str = "512m"
    cpu_limit: str = "1.0"
    pids_limit: int = 128
    tmpfs_size: str = "128m"

    def __post_init__(self) -> None:
        # Local development uses the reviewed tag. A dedicated remote host may
        # additionally approve exactly one digest-pinned image via environment.
        approved_image = os.getenv("INGINITRON_SANDBOX_APPROVED_IMAGE", "").strip()
        if approved_image and not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._/:+-]{0,200}@sha256:[a-f0-9]{64}",
            approved_image,
        ):
            raise ValueError(
                "INGINITRON_SANDBOX_APPROVED_IMAGE must be an image pinned by SHA-256 digest"
            )
        allowed_images = {DEFAULT_IMAGE}
        if approved_image:
            allowed_images.add(approved_image)
        if self.image not in allowed_images:
            raise ValueError("Sandbox image is not in the approved local/remote image allowlist")
        if not 1 <= self.timeout_seconds <= 300:
            raise ValueError("timeout_seconds must be between 1 and 300")
        if not 1 <= self.pids_limit <= 256:
            raise ValueError("pids_limit must be between 1 and 256")
        memory = _MEMORY_RE.fullmatch(self.memory_limit)
        if not memory or not 128 <= int(memory.group(1)) <= 2048:
            raise ValueError("memory_limit must be between 128m and 2048m")
        if not _CPU_RE.fullmatch(self.cpu_limit) or not 0 < float(self.cpu_limit) <= 2.0:
            raise ValueError("cpu_limit must be greater than 0 and at most 2.0")
        tmpfs = _MEMORY_RE.fullmatch(self.tmpfs_size)
        if not tmpfs or not 16 <= int(tmpfs.group(1)) <= 256:
            raise ValueError("tmpfs_size must be between 16m and 256m")


@dataclass(frozen=True)
class SandboxResult:
    status: Literal["passed", "failed", "timeout", "unavailable", "error"]
    returncode: int | None
    stdout: str
    stderr: str
    command: tuple[str, ...]
    message: str


def _clip(value: str) -> str:
    return value[-_MAX_OUTPUT_CHARS:]


def _is_secret_file(name: str) -> bool:
    lower = name.lower()
    return (
        lower in _SECRET_NAMES
        or lower.startswith(".env")
        or lower.endswith(tuple(_SECRET_SUFFIXES))
        or lower.endswith((".pem", ".key"))
    )


@contextmanager
def _sanitized_snapshot(source: Path) -> Iterator[Path]:
    """Copy regular project files into a bounded snapshot, excluding secrets.

    Symlinks and special files are never followed or copied. The source tree is
    left untouched. Snapshot contents are mounted read-only into Docker.
    """
    with tempfile.TemporaryDirectory(prefix="inginitron-sandbox-") as temp:
        destination = Path(temp) / "workspace"
        destination.mkdir()
        file_count = 0
        total_bytes = 0
        for current, dirs, files in os.walk(source, topdown=True, followlinks=False):
            current_path = Path(current)
            kept_dirs = []
            for dirname in dirs:
                candidate = current_path / dirname
                if dirname not in _IGNORED_DIRS and not candidate.is_symlink():
                    kept_dirs.append(dirname)
            dirs[:] = kept_dirs
            relative = current_path.relative_to(source)
            target_dir = destination / relative
            target_dir.mkdir(parents=True, exist_ok=True)
            for filename in files:
                source_file = current_path / filename
                if _is_secret_file(filename) or source_file.is_symlink():
                    continue
                try:
                    if not source_file.is_file():
                        continue
                    size = source_file.stat().st_size
                except OSError:
                    continue
                file_count += 1
                total_bytes += size
                if file_count > _MAX_SNAPSHOT_FILES:
                    raise ValueError("Workspace exceeds the 5,000-file sandbox snapshot limit")
                if total_bytes > _MAX_SNAPSHOT_BYTES:
                    raise ValueError("Workspace exceeds the 250 MB sandbox snapshot limit")
                target_file = target_dir / filename
                shutil.copyfile(source_file, target_file)
        yield destination


def _build_command(project_root: Path, config: SandboxConfig, container_name: str) -> list[str]:
    return [
        "docker", "run", "--pull=never", "--detach", "--name", container_name,
        "--network", "none", "--read-only", "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--pids-limit", str(config.pids_limit),
        "--memory", config.memory_limit, "--memory-swap", config.memory_limit,
        "--cpus", config.cpu_limit, "--user", "65532:65532",
        "--tmpfs", f"/tmp:rw,noexec,nosuid,size={config.tmpfs_size}",
        "--mount", f"type=bind,source={str(project_root)},target=/workspace,readonly",
        "--workdir", "/workspace", "--env", "HOME=/tmp",
        "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "PYTHONUNBUFFERED=1",
        "--label", "com.inginitron.sandbox=true",
        config.image, "python", "-m", "pytest", "-q", "-p", "no:cacheprovider",
    ]


def _run_cli(args: list[str], timeout: int = 15) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args, shell=False, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=timeout, check=False,
    )


def _read_bounded_logs(container_name: str) -> tuple[str, str]:
    proc = subprocess.Popen(
        ["docker", "logs", "--tail", "2000", container_name],
        shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", bufsize=0,
    )
    buffers = {"stdout": deque(), "stderr": deque()}
    sizes = {"stdout": 0, "stderr": 0}
    lock = threading.Lock()

    def drain(key: str, stream) -> None:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            with lock:
                buffers[key].append(chunk)
                sizes[key] += len(chunk)
                while sizes[key] > _MAX_OUTPUT_CHARS and buffers[key]:
                    excess = sizes[key] - _MAX_OUTPUT_CHARS
                    first = buffers[key][0]
                    if len(first) <= excess:
                        buffers[key].popleft()
                        sizes[key] -= len(first)
                    else:
                        buffers[key][0] = first[excess:]
                        sizes[key] -= excess

    threads = [
        threading.Thread(target=drain, args=("stdout", proc.stdout), daemon=True),
        threading.Thread(target=drain, args=("stderr", proc.stderr), daemon=True),
    ]
    for thread in threads:
        thread.start()
    proc.wait(timeout=20)
    for thread in threads:
        thread.join(timeout=5)
    with lock:
        return "".join(buffers["stdout"]), "".join(buffers["stderr"])


def _cleanup_container(name: str, *, force: bool) -> tuple[bool, str]:
    errors = []
    if force:
        try:
            killed = _run_cli(["docker", "kill", name], timeout=12)
            if killed.returncode not in (0, 1):
                errors.append(killed.stderr.strip() or "docker kill failed")
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"docker kill failed: {exc}")
    try:
        removed = _run_cli(["docker", "rm", "--force", name], timeout=15)
        if removed.returncode != 0:
            errors.append(removed.stderr.strip() or "docker rm failed")
    except (OSError, subprocess.TimeoutExpired) as exc:
        errors.append(f"docker rm failed: {exc}")
    return not errors, "; ".join(errors)


def run_pytest_sandbox(
    project_root: str | Path,
    config: SandboxConfig | None = None,
) -> SandboxResult:
    """Run fixed pytest in a sanitized snapshot and explicitly manage container lifecycle."""
    config = config or SandboxConfig()
    try:
        root = Path(project_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        return SandboxResult("error", None, "", "", (), f"Invalid project path: {exc}")
    if not root.is_dir():
        return SandboxResult("error", None, "", "", (), "Project path is not a directory")

    name = f"inginitron-sandbox-{uuid.uuid4().hex}"
    try:
        with _sanitized_snapshot(root) as snapshot:
            command = _build_command(snapshot, config, name)
            try:
                created = _run_cli(command, timeout=30)
            except FileNotFoundError:
                return SandboxResult("unavailable", None, "", "", tuple(command),
                                     "Docker CLI was not found. Install Docker Engine.")
            except (OSError, subprocess.TimeoutExpired) as exc:
                return SandboxResult("error", None, "", str(exc), tuple(command),
                                     "Could not create sandbox container")
            if created.returncode != 0:
                return SandboxResult("error", created.returncode, "", created.stderr[-_MAX_OUTPUT_CHARS:],
                                     tuple(command), "Docker could not create the sandbox container")

            try:
                waiter = subprocess.Popen(
                    ["docker", "wait", name], shell=False, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                )
                try:
                    wait_stdout, wait_stderr = waiter.communicate(timeout=config.timeout_seconds)
                    returncode = int(wait_stdout.strip().splitlines()[-1])
                except (subprocess.TimeoutExpired, ValueError):
                    waiter.kill()
                    waiter.communicate()
                    stdout, stderr = _read_bounded_logs(name)
                    cleaned, cleanup_error = _cleanup_container(name, force=True)
                    message = f"Sandbox exceeded the {config.timeout_seconds}-second time limit."
                    if not cleaned:
                        message += f" Container cleanup could not be confirmed: {cleanup_error}"
                    return SandboxResult("timeout", None, stdout, stderr, tuple(command), message)
                stdout, stderr = _read_bounded_logs(name)
                cleaned, cleanup_error = _cleanup_container(name, force=False)
                if not cleaned:
                    return SandboxResult("error", returncode, stdout, stderr, tuple(command),
                                         f"Sandbox finished but container cleanup failed: {cleanup_error}")
                if returncode == 0:
                    return SandboxResult("passed", 0, stdout, stderr, tuple(command),
                                         "Tests passed inside the isolated Docker sandbox.")
                return SandboxResult("failed", returncode, stdout, stderr, tuple(command),
                                     f"Sandbox test process exited with code {returncode}.")
            except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
                cleaned, cleanup_error = _cleanup_container(name, force=True)
                detail = f"Sandbox execution failed: {exc}"
                if not cleaned:
                    detail += f"; cleanup could not be confirmed: {cleanup_error}"
                return SandboxResult("error", None, "", detail, tuple(command), detail)
    except ValueError as exc:
        return SandboxResult("error", None, "", "", (), str(exc))
