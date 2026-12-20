"""Authenticated Railway-to-private-sandbox client.

The client sends only a sanitized tar.gz workspace snapshot. The service key is
never forwarded into the execution container.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import tarfile
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .runner import (
    SandboxConfig,
    SandboxResult,
    _MAX_SNAPSHOT_BYTES,
    _MAX_SNAPSHOT_FILES,
    _sanitized_snapshot,
)

_MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
_MAX_OUTPUT_CHARS = 20_000
_MAX_RESPONSE_BYTES = 64 * 1024
_ENDPOINT_PATH = "/v1/runs"


def _config_payload(config: SandboxConfig) -> dict[str, object]:
    return {
        "timeout_seconds": config.timeout_seconds,
        "memory_limit": config.memory_limit,
        "cpu_limit": config.cpu_limit,
        "pids_limit": config.pids_limit,
        "tmpfs_size": config.tmpfs_size,
    }


def _config_header(config: SandboxConfig) -> str:
    raw = json.dumps(_config_payload(config), separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _canonical_request(timestamp: str, nonce: str, body_sha256: str, config_header: str) -> bytes:
    return "\n".join((
        "POST",
        _ENDPOINT_PATH,
        timestamp,
        nonce,
        body_sha256,
        config_header,
    )).encode("utf-8")


def _build_archive(snapshot: Path) -> bytes:
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b") as spool:
        with tarfile.open(fileobj=spool, mode="w:gz") as archive:
            count = 0
            total = 0
            for path in sorted(snapshot.rglob("*")):
                if path.is_symlink() or not path.is_file():
                    continue
                relative = path.relative_to(snapshot).as_posix()
                size = path.stat().st_size
                count += 1
                total += size
                if count > _MAX_SNAPSHOT_FILES or total > _MAX_SNAPSHOT_BYTES:
                    raise ValueError("Workspace exceeds the sandbox snapshot limits.")
                info = archive.gettarinfo(str(path), arcname=relative)
                info.uid = info.gid = 65532
                info.uname = info.gname = ""
                info.mode = 0o400
                with path.open("rb") as source:
                    archive.addfile(info, source)
            if count == 0:
                raise ValueError("Workspace snapshot contains no project files.")
        spool.seek(0, os.SEEK_END)
        size = spool.tell()
        if size <= 0:
            raise ValueError("Workspace snapshot is empty.")
        if size > _MAX_ARCHIVE_BYTES:
            raise ValueError("Compressed workspace archive exceeds the 50 MB transfer limit.")
        spool.seek(0)
        return spool.read()


def _read_bounded_response(response: httpx.Response) -> bytes:
    """Read a response without allowing an unbounded in-memory body."""
    content_length = response.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError:
            raise ValueError("Remote sandbox returned an invalid response length.") from None
        if declared_length < 0:
            raise ValueError("Remote sandbox returned an invalid response length.")
        if declared_length > _MAX_RESPONSE_BYTES:
            raise ValueError("Remote sandbox response exceeded the size limit.")

    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > _MAX_RESPONSE_BYTES:
            raise ValueError("Remote sandbox response exceeded the size limit.")
        chunks.append(chunk)
    return b"".join(chunks)


def run_remote_pytest_sandbox(
    project_root: str | Path,
    config: SandboxConfig | None = None,
) -> SandboxResult:
    config = config or SandboxConfig()
    command = ("remote-sandbox", "POST", _ENDPOINT_PATH)
    base_url = os.getenv("SANDBOX_REMOTE_URL", "").strip().rstrip("/")
    secret = os.getenv("SANDBOX_REMOTE_HMAC_SECRET", "")
    parsed_url = urlsplit(base_url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.netloc
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.path not in {"", "/"}
        or parsed_url.query
        or parsed_url.fragment
    ):
        return SandboxResult("unavailable", None, "", "", command,
                             "SANDBOX_REMOTE_URL must be a clean HTTPS origin on the private network.")
    if len(secret.encode("utf-8")) < 32:
        return SandboxResult("unavailable", None, "", "", command,
                             "SANDBOX_REMOTE_HMAC_SECRET must contain at least 32 bytes.")

    try:
        root = Path(project_root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Project path is not a directory.")
        with _sanitized_snapshot(root) as snapshot:
            body = _build_archive(snapshot)

        timestamp = str(int(time.time()))
        nonce = secrets.token_urlsafe(24)
        body_hash = hashlib.sha256(body).hexdigest()
        config_header = _config_header(config)
        signature = hmac.new(
            secret.encode("utf-8"),
            _canonical_request(timestamp, nonce, body_hash, config_header),
            hashlib.sha256,
        ).hexdigest()
        headers = {
            "Content-Type": "application/gzip",
            "X-INGINITRON-Timestamp": timestamp,
            "X-INGINITRON-Nonce": nonce,
            "X-INGINITRON-Content-SHA256": body_hash,
            "X-INGINITRON-Config": config_header,
            "X-INGINITRON-Signature": signature,
        }
        timeout = httpx.Timeout(
            timeout=float(config.timeout_seconds + 75),
            connect=10.0,
            read=float(config.timeout_seconds + 60),
            write=30.0,
            pool=5.0,
        )
        with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
            with client.stream(
                "POST", f"{base_url}{_ENDPOINT_PATH}", content=body, headers=headers
            ) as response:
                if response.status_code != 200:
                    status = "unavailable" if response.status_code in {429, 502, 503, 504} else "error"
                    return SandboxResult(
                        status, None, "", "", command,
                        f"Remote sandbox rejected the request (HTTP {response.status_code}).",
                    )
                response_body = _read_bounded_response(response)
        data = json.loads(response_body)
        allowed = {"passed", "failed", "timeout", "unavailable", "error"}
        if not isinstance(data, dict):
            raise ValueError("Remote sandbox returned an invalid result.")
        result_status = data.get("status")
        returncode = data.get("returncode")
        if result_status not in allowed or (
            returncode is not None and (isinstance(returncode, bool) or not isinstance(returncode, int))
        ):
            raise ValueError("Remote sandbox returned an invalid result status.")
        return SandboxResult(
            status=result_status,
            returncode=returncode,
            stdout=str(data.get("stdout", ""))[-_MAX_OUTPUT_CHARS:],
            stderr=str(data.get("stderr", ""))[-_MAX_OUTPUT_CHARS:],
            command=command,
            message=str(data.get("message", "Remote sandbox completed."))[:2000],
        )
    except (OSError, RuntimeError, ValueError, tarfile.TarError, httpx.HTTPError) as exc:
        return SandboxResult("error", None, "", "", command,
                             f"Remote sandbox execution failed: {type(exc).__name__}.")
