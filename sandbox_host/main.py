"""Private, authenticated API for executing sanitized pytest snapshots."""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import os
import re
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.sandbox.runner import SandboxConfig, run_pytest_sandbox
from sandbox_host.archive import MAX_ARCHIVE_BYTES, extract_workspace_archive
from sandbox_host.security import verify_signed_request

app = FastAPI(
    title="INGINITRON Private Sandbox",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

_run_slots: asyncio.Semaphore | None = None


def _secret() -> str:
    value = os.getenv("INGINITRON_SANDBOX_HMAC_SECRET", "")
    if len(value.encode("utf-8")) < 32:
        raise RuntimeError("INGINITRON_SANDBOX_HMAC_SECRET must contain at least 32 bytes.")
    return value


def _nonce_db() -> str:
    return os.getenv(
        "INGINITRON_SANDBOX_NONCE_DB",
        "/var/lib/inginitron-sandbox/nonces.sqlite3",
    )


def _approved_image() -> str:
    image = os.getenv("INGINITRON_SANDBOX_APPROVED_IMAGE", "").strip()
    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._/:+-]{0,200}@sha256:[a-f0-9]{64}",
        image,
    ):
        raise RuntimeError(
            "INGINITRON_SANDBOX_APPROVED_IMAGE must be a pre-pulled SHA-256 digest reference."
        )
    return image


def _parse_config(encoded: str, image: str) -> SandboxConfig:
    if len(encoded) > 2048:
        raise ValueError("Invalid sandbox configuration.")
    padded = encoded + "=" * (-len(encoded) % 4)
    try:
        decoded = base64.b64decode(padded.encode(), altchars=b"-_", validate=True)
        data = json.loads(decoded.decode())
    except (ValueError, UnicodeDecodeError, binascii.Error):
        raise ValueError("Invalid sandbox configuration.") from None
    expected = {"timeout_seconds", "memory_limit", "cpu_limit", "pids_limit", "tmpfs_size"}
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Invalid sandbox configuration.")
    return SandboxConfig(image=image, **data)


async def _read_limited_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_ARCHIVE_BYTES:
                raise HTTPException(413, "Workspace archive exceeds the transfer limit.")
        except ValueError:
            raise HTTPException(400, "Invalid Content-Length header.") from None
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_ARCHIVE_BYTES:
            raise HTTPException(413, "Workspace archive exceeds the transfer limit.")
        chunks.append(chunk)
    return b"".join(chunks)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "inginitron-private-sandbox"}


@app.post("/v1/runs")
async def create_run(request: Request):
    global _run_slots
    if request.headers.get("content-type", "").split(";")[0].lower() != "application/gzip":
        raise HTTPException(415, "Expected an application/gzip workspace archive.")

    try:
        secret = _secret()
        image = _approved_image()
    except RuntimeError as exc:
        raise HTTPException(503, "Sandbox host is not configured.") from exc

    if _run_slots is None:
        try:
            max_concurrent = int(os.getenv("INGINITRON_SANDBOX_MAX_CONCURRENT", "2"))
        except ValueError:
            raise HTTPException(503, "Sandbox host concurrency is misconfigured.") from None
        if not 1 <= max_concurrent <= 8:
            raise HTTPException(503, "Sandbox host concurrency is misconfigured.")
        _run_slots = asyncio.Semaphore(max_concurrent)

    # Reserve capacity before accepting the upload so concurrent callers cannot
    # exhaust host memory by streaming many maximum-sized archives at once.
    try:
        await asyncio.wait_for(_run_slots.acquire(), timeout=0.05)
    except asyncio.TimeoutError:
        raise HTTPException(429, "Sandbox host is at capacity. Retry later.") from None

    try:
        timestamp = request.headers.get("x-inginitron-timestamp", "")
        nonce = request.headers.get("x-inginitron-nonce", "")
        body_hash = request.headers.get("x-inginitron-content-sha256", "")
        config_header = request.headers.get("x-inginitron-config", "")
        signature = request.headers.get("x-inginitron-signature", "")
        body = await _read_limited_body(request)

        if not verify_signed_request(
            timestamp=timestamp,
            nonce=nonce,
            body_sha256=body_hash,
            config_header=config_header,
            signature=signature,
            body=body,
            secret=secret,
            nonce_db=_nonce_db(),
        ):
            raise HTTPException(401, "Sandbox request authentication failed.")

        try:
            config = _parse_config(config_header, image)
        except (TypeError, ValueError) as exc:
            raise HTTPException(400, "Sandbox execution configuration is invalid.") from exc

        with tempfile.TemporaryDirectory(prefix="inginitron-remote-run-") as temp:
            workspace = Path(temp) / "workspace"
            try:
                await run_in_threadpool(extract_workspace_archive, body, workspace)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from None
            result = await run_in_threadpool(run_pytest_sandbox, workspace, config)
        return JSONResponse({
            "status": result.status,
            "returncode": result.returncode,
            "stdout": result.stdout[-20_000:],
            "stderr": result.stderr[-20_000:],
            "message": result.message[:2000],
        })
    finally:
        _run_slots.release()
