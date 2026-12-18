"""Run a fixed pytest command inside a resource-limited Docker container.

The project workspace is mounted read-only. No application environment variables
or secrets are forwarded. Docker must be installed and the sandbox image must
already exist locally.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import threading
from collections import deque
from typing import Literal


DEFAULT_IMAGE = "devpilot-sandbox:py313-v2"
_MAX_OUTPUT_CHARS = 20_000
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}$")


@dataclass(frozen=True)
class SandboxConfig:
    image: str = DEFAULT_IMAGE
    timeout_seconds: int = 150
    memory_limit: str = "512m"
    cpu_limit: str = "1.0"
    pids_limit: int = 128
    tmpfs_size: str = "128m"

    def __post_init__(self) -> None:
        if not _IMAGE_RE.fullmatch(self.image):
            raise ValueError("Invalid sandbox image reference")
        if not 1 <= self.timeout_seconds <= 900:
            raise ValueError("timeout_seconds must be between 1 and 900")
        if not 1 <= self.pids_limit <= 1024:
            raise ValueError("pids_limit must be between 1 and 1024")
        if not re.fullmatch(r"[1-9][0-9]*m", self.memory_limit):
            raise ValueError("memory_limit must be a positive value in megabytes")
        if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", self.cpu_limit) or float(self.cpu_limit) <= 0:
            raise ValueError("cpu_limit must be a positive CPU quota")
        if not re.fullmatch(r"[1-9][0-9]*m", self.tmpfs_size):
            raise ValueError("tmpfs_size must be a positive value in megabytes")


@dataclass(frozen=True)
class SandboxResult:
    status: Literal["passed", "failed", "timeout", "unavailable", "error"]
    returncode: int | None
    stdout: str
    stderr: str
    command: tuple[str, ...]
    message: str


def _clip(value: str) -> str:
    if len(value) <= _MAX_OUTPUT_CHARS:
        return value
    return value[-_MAX_OUTPUT_CHARS:]


def _build_command(project_root: Path, config: SandboxConfig) -> list[str]:
    # Arguments are always passed as a list; no shell is involved.
    return [
        "docker", "run", "--pull=never", "--rm",
        "--network", "none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--pids-limit", str(config.pids_limit),
        "--memory", config.memory_limit,
        "--cpus", config.cpu_limit,
        "--user", "65532:65532",
        "--tmpfs", f"/tmp:rw,noexec,nosuid,size={config.tmpfs_size}",
        "--mount", f"type=bind,source={str(project_root)},target=/workspace,readonly",
        "--workdir", "/workspace",
        "--env", "HOME=/tmp",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONUNBUFFERED=1",
        config.image,
        "python", "-m", "pytest", "-q", "-p", "no:cacheprovider",
    ]


def run_pytest_sandbox(
    project_root: str | Path,
    config: SandboxConfig | None = None,
) -> SandboxResult:
    """Run repository pytest tests in a no-network, read-only Docker container.

    This deliberately runs only pytest; callers cannot supply arbitrary commands,
    environment variables, mounts, or Docker options.
    """
    config = config or SandboxConfig()
    try:
        root = Path(project_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        return SandboxResult("error", None, "", "", (), f"Invalid project path: {exc}")

    if not root.is_dir():
        return SandboxResult("error", None, "", "", (), "Project path is not a directory")

    command = _build_command(root, config)
    try:
        process = subprocess.Popen(
            command, shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=0,
        )
    except FileNotFoundError:
        return SandboxResult("unavailable", None, "", "", tuple(command),
                             "Docker CLI was not found. Install Docker Desktop or Docker Engine.")
    except OSError as exc:
        return SandboxResult("error", None, "", str(exc), tuple(command), "Could not start Docker")

    # Drain both pipes concurrently while retaining only a bounded tail. This
    # prevents a noisy test process from exhausting the API server's memory.
    buffers = {"stdout": deque(), "stderr": deque()}
    sizes = {"stdout": 0, "stderr": 0}
    buffer_lock = threading.Lock()

    def drain(name: str, stream) -> None:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            with buffer_lock:
                buffers[name].append(chunk)
                sizes[name] += len(chunk)
                while sizes[name] > _MAX_OUTPUT_CHARS and buffers[name]:
                    excess = sizes[name] - _MAX_OUTPUT_CHARS
                    first = buffers[name][0]
                    if len(first) <= excess:
                        buffers[name].popleft()
                        sizes[name] -= len(first)
                    else:
                        buffers[name][0] = first[excess:]
                        sizes[name] -= excess

    readers = [
        threading.Thread(target=drain, args=("stdout", process.stdout), daemon=True),
        threading.Thread(target=drain, args=("stderr", process.stderr), daemon=True),
    ]
    for reader in readers:
        reader.start()
    try:
        returncode = process.wait(timeout=config.timeout_seconds)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        for reader in readers:
            reader.join(timeout=5)
        with buffer_lock:
            stdout = "".join(buffers["stdout"])
            stderr = "".join(buffers["stderr"])
        return SandboxResult("timeout", None, stdout, stderr, tuple(command),
                             f"Sandbox exceeded the {config.timeout_seconds}-second time limit.")
    for reader in readers:
        reader.join()
    with buffer_lock:
        stdout = "".join(buffers["stdout"])
        stderr = "".join(buffers["stderr"])

    stdout, stderr = _clip(stdout), _clip(stderr)
    if returncode == 0:
        status: Literal["passed", "failed", "timeout", "unavailable", "error"] = "passed"
        message = "Tests passed inside the isolated Docker sandbox."
    else:
        status = "failed"
        message = f"Sandbox test process exited with code {returncode}."
    return SandboxResult(status, returncode, stdout, stderr, tuple(command), message)
