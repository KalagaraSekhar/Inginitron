import hashlib
import hmac
import json
from contextlib import contextmanager
from pathlib import Path

from app.sandbox import remote_client
from app.sandbox.runner import SandboxConfig


class FakeResponse:
    status_code = 200
    headers = {"content-length": "89"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_bytes(self):
        import json
        payload = json.dumps({
            "status": "passed",
            "returncode": 0,
            "stdout": "3 passed",
            "stderr": "",
            "message": "Tests passed.",
        }).encode()
        yield payload


class FakeClient:
    captured = None

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url, content, headers):
        FakeClient.captured = (method, url, content, headers, self.kwargs)
        return FakeResponse()


def test_remote_client_signs_sanitized_snapshot(monkeypatch, tmp_path):
    (tmp_path / "main.py").write_text("print('hello')", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=do-not-send", encoding="utf-8")
    monkeypatch.setenv("SANDBOX_REMOTE_URL", "https://sandbox.private.example")
    secret = "a" * 48
    monkeypatch.setenv("SANDBOX_REMOTE_HMAC_SECRET", secret)
    monkeypatch.setattr(remote_client.httpx, "Client", FakeClient)

    result = remote_client.run_remote_pytest_sandbox(tmp_path, SandboxConfig())
    assert result.status == "passed"
    method, url, body, headers, options = FakeClient.captured
    assert method == "POST"
    assert url == "https://sandbox.private.example/v1/runs"
    assert b"SECRET=do-not-send" not in body
    digest = hashlib.sha256(body).hexdigest()
    assert headers["X-INGINITRON-Content-SHA256"] == digest
    canonical = remote_client._canonical_request(
        headers["X-INGINITRON-Timestamp"],
        headers["X-INGINITRON-Nonce"],
        digest,
        headers["X-INGINITRON-Config"],
    )
    expected = hmac.new(secret.encode(), canonical, hashlib.sha256).hexdigest()
    assert hmac.compare_digest(headers["X-INGINITRON-Signature"], expected)
    assert options["trust_env"] is False


def test_remote_client_requires_https(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_REMOTE_URL", "http://public.example")
    monkeypatch.setenv("SANDBOX_REMOTE_HMAC_SECRET", "a" * 48)
    result = remote_client.run_remote_pytest_sandbox(tmp_path)
    assert result.status == "unavailable"
    assert "HTTPS" in result.message


def test_remote_client_rejects_short_service_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_REMOTE_URL", "https://sandbox.private.example")
    monkeypatch.setenv("SANDBOX_REMOTE_HMAC_SECRET", "short")
    result = remote_client.run_remote_pytest_sandbox(tmp_path)
    assert result.status == "unavailable"
    assert "32 bytes" in result.message


def test_remote_client_rejects_oversized_streamed_response():
    class OversizedResponse:
        headers = {}

        def iter_bytes(self):
            yield b"x" * (remote_client._MAX_RESPONSE_BYTES + 1)

    import pytest
    with pytest.raises(ValueError, match="exceeded the size limit"):
        remote_client._read_bounded_response(OversizedResponse())


def test_remote_client_rejects_oversized_content_length():
    class OversizedResponse:
        headers = {"content-length": str(remote_client._MAX_RESPONSE_BYTES + 1)}

        def iter_bytes(self):
            raise AssertionError("The response body must not be read.")
            yield b""

    import pytest
    with pytest.raises(ValueError, match="exceeded the size limit"):
        remote_client._read_bounded_response(OversizedResponse())
