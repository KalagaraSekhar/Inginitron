import asyncio
import hashlib
import hmac
import io
import json
import tarfile
import time
import threading

import httpx

from app.sandbox.runner import SandboxResult
from sandbox_host import main as host


def _request_headers(body, secret, nonce):
    timestamp = str(int(time.time()))
    digest = hashlib.sha256(body).hexdigest()
    config = {
        "timeout_seconds": 15,
        "memory_limit": "512m",
        "cpu_limit": "1.0",
        "pids_limit": 128,
        "tmpfs_size": "128m",
    }
    import base64
    config_header = base64.urlsafe_b64encode(
        json.dumps(config, separators=(",", ":"), sort_keys=True).encode()
    ).decode().rstrip("=")
    from sandbox_host.security import canonical_request
    signature = hmac.new(
        secret.encode(),
        canonical_request(timestamp, nonce, digest, config_header),
        hashlib.sha256,
    ).hexdigest()
    return {
        "Content-Type": "application/gzip",
        "X-INGINITRON-Timestamp": timestamp,
        "X-INGINITRON-Nonce": nonce,
        "X-INGINITRON-Content-SHA256": digest,
        "X-INGINITRON-Config": config_header,
        "X-INGINITRON-Signature": signature,
    }


def _tar():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        payload = b"def test_ok(): assert True\n"
        info = tarfile.TarInfo("test_sample.py")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    return stream.getvalue()


def test_private_host_api_authenticates_and_runs(monkeypatch, tmp_path):
    secret = "z" * 48
    digest_image = "registry.example/sandbox@sha256:" + ("a" * 64)
    monkeypatch.setenv("INGINITRON_SANDBOX_HMAC_SECRET", secret)
    monkeypatch.setenv("INGINITRON_SANDBOX_APPROVED_IMAGE", digest_image)
    monkeypatch.setenv("INGINITRON_SANDBOX_NONCE_DB", str(tmp_path / "nonces.sqlite3"))
    monkeypatch.setenv("INGINITRON_SANDBOX_MAX_CONCURRENT", "1")
    host._run_slots = None
    monkeypatch.setattr(
        host, "run_pytest_sandbox",
        lambda workspace, config: SandboxResult("passed", 0, "1 passed", "", (), "OK"),
    )
    body = _tar()
    headers = _request_headers(body, secret, "api-nonce-1")

    async def call():
        transport = httpx.ASGITransport(app=host.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            first = await client.post("/v1/runs", content=body, headers=headers)
            replay = await client.post("/v1/runs", content=body, headers=headers)
            return first, replay

    first, replay = asyncio.run(call())
    assert first.status_code == 200
    assert first.json()["status"] == "passed"
    assert replay.status_code == 401


def test_archive_extraction_runs_off_event_loop(monkeypatch, tmp_path):
    secret = "z" * 48
    digest_image = "registry.example/sandbox@sha256:" + ("b" * 64)
    monkeypatch.setenv("INGINITRON_SANDBOX_HMAC_SECRET", secret)
    monkeypatch.setenv("INGINITRON_SANDBOX_APPROVED_IMAGE", digest_image)
    monkeypatch.setenv("INGINITRON_SANDBOX_NONCE_DB", str(tmp_path / "nonces.sqlite3"))
    monkeypatch.setenv("INGINITRON_SANDBOX_MAX_CONCURRENT", "1")
    host._run_slots = None
    extraction_threads = []
    original_extract = host.extract_workspace_archive

    def record_extract(body, workspace):
        extraction_threads.append(threading.current_thread().name)
        return original_extract(body, workspace)

    monkeypatch.setattr(host, "extract_workspace_archive", record_extract)
    monkeypatch.setattr(
        host, "run_pytest_sandbox",
        lambda workspace, config: SandboxResult("passed", 0, "1 passed", "", (), "OK"),
    )
    body = _tar()
    headers = _request_headers(body, secret, "api-extract-thread-1")

    async def call():
        transport = httpx.ASGITransport(app=host.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/v1/runs", content=body, headers=headers)

    response = asyncio.run(call())
    assert response.status_code == 200
    assert extraction_threads
    assert extraction_threads[0] != threading.current_thread().name
