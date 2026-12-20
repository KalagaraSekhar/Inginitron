from pathlib import Path

import app.sandbox as sandbox


def test_development_defaults_to_local(monkeypatch, tmp_path):
    monkeypatch.delenv("SANDBOX_BACKEND", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setattr(sandbox, "run_local_pytest_sandbox",
                        lambda root, config=None: "local")
    assert sandbox.run_pytest_sandbox(tmp_path) == "local"


def test_production_without_remote_configuration_fails_closed(monkeypatch, tmp_path):
    monkeypatch.delenv("SANDBOX_BACKEND", raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    result = sandbox.run_pytest_sandbox(tmp_path)
    assert result.status == "unavailable"
    assert "SANDBOX_BACKEND=remote" in result.message


def test_unknown_backend_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SANDBOX_BACKEND", "host")
    result = sandbox.run_pytest_sandbox(tmp_path)
    assert result.status == "error"
    assert "local" in result.message and "remote" in result.message


def test_production_cannot_select_local_backend(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SANDBOX_BACKEND", "local")
    result = sandbox.run_pytest_sandbox(tmp_path)
    assert result.status == "unavailable"
    assert "local Docker execution is disabled" in result.message
