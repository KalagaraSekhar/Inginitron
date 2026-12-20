from pathlib import Path
import subprocess

import pytest

from app.sandbox import SandboxConfig
from app.sandbox import runner


class FakeWaiter:
    def __init__(self, timeout=False):
        self.timeout = timeout
        self.killed = False

    def communicate(self, timeout=None):
        if self.timeout and timeout is not None:
            raise subprocess.TimeoutExpired(["docker", "wait"], timeout)
        return ("137\n" if self.timeout else "0\n", "")

    def kill(self):
        self.killed = True


def _success(*args, **kwargs):
    return subprocess.CompletedProcess(args[0], 0, stdout="container-id\n", stderr="")


def test_config_rejects_unapproved_image():
    with pytest.raises(ValueError, match="allowlist"):
        SandboxConfig(image="attacker.example/evil:latest")


def test_config_rejects_unbounded_timeout():
    with pytest.raises(ValueError):
        SandboxConfig(timeout_seconds=301)


@pytest.mark.parametrize("kwargs", [
    {"memory_limit": "4096m"},
    {"cpu_limit": "8"},
    {"pids_limit": 1024},
    {"tmpfs_size": "1024m"},
])
def test_config_rejects_excessive_resources(kwargs):
    with pytest.raises(ValueError):
        SandboxConfig(**kwargs)


def test_nonexistent_project_path_returns_error(tmp_path):
    result = runner.run_pytest_sandbox(tmp_path / "missing")
    assert result.status == "error"
    assert "Invalid project path" in result.message


def test_file_path_is_rejected(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("x")
    result = runner.run_pytest_sandbox(path)
    assert result.status == "error"
    assert "not a directory" in result.message


def test_command_has_required_isolation_and_lifecycle_flags(tmp_path):
    cmd = runner._build_command(tmp_path, SandboxConfig(), "inginitron-sandbox-test")
    assert cmd[:5] == ["docker", "run", "--pull=never", "--detach", "--name"]
    assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd
    assert "--memory-swap" in cmd
    assert "--label" in cmd
    assert cmd[-6:] == ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]


def test_snapshot_excludes_secrets_symlinks_and_heavy_dirs(tmp_path):
    (tmp_path / "main.py").write_text("print('ok')")
    (tmp_path / ".env").write_text("SECRET=never-copy")
    (tmp_path / ".env.production").write_text("SECRET=never-copy")
    (tmp_path / "private.pem").write_text("private")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("git data")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("module")
    (tmp_path / "linked.txt").symlink_to(tmp_path / "main.py")

    with runner._sanitized_snapshot(tmp_path) as snapshot:
        assert (snapshot / "main.py").read_text() == "print('ok')"
        assert not (snapshot / ".env").exists()
        assert not (snapshot / ".env.production").exists()
        assert not (snapshot / "private.pem").exists()
        assert not (snapshot / ".git").exists()
        assert not (snapshot / "node_modules").exists()
        assert not (snapshot / "linked.txt").exists()


def test_successful_run_removes_container(tmp_path, monkeypatch):
    cli_calls = []
    monkeypatch.setattr(runner, "_run_cli", lambda args, timeout=15: (
        cli_calls.append(args) or _success(args)
    ))
    monkeypatch.setattr(runner, "_read_bounded_logs", lambda name: ("2 passed", ""))
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: FakeWaiter())

    result = runner.run_pytest_sandbox(tmp_path)
    assert result.status == "passed"
    assert any(call[1:3] == ["rm", "--force"] for call in cli_calls)


def test_timeout_kills_and_removes_daemon_container(tmp_path, monkeypatch):
    cli_calls = []
    cleanup_calls = []
    monkeypatch.setattr(runner, "_run_cli", lambda args, timeout=15: (
        cli_calls.append(args) or _success(args)
    ))
    monkeypatch.setattr(runner, "_read_bounded_logs", lambda name: ("partial", ""))
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: FakeWaiter(timeout=True))
    monkeypatch.setattr(runner, "_cleanup_container", lambda name, force: (
        cleanup_calls.append((name, force)) or (True, "")
    ))

    result = runner.run_pytest_sandbox(tmp_path, SandboxConfig(timeout_seconds=1))
    assert result.status == "timeout"
    assert cleanup_calls and cleanup_calls[0][1] is True
    assert "time limit" in result.message


def test_timeout_reports_unconfirmed_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_run_cli", lambda args, timeout=15: _success(args))
    monkeypatch.setattr(runner, "_read_bounded_logs", lambda name: ("", ""))
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: FakeWaiter(timeout=True))
    monkeypatch.setattr(runner, "_cleanup_container", lambda name, force: (False, "daemon unavailable"))

    result = runner.run_pytest_sandbox(tmp_path, SandboxConfig(timeout_seconds=1))
    assert result.status == "timeout"
    assert "cleanup could not be confirmed" in result.message


def test_missing_docker_is_unavailable(tmp_path, monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("docker missing")
    monkeypatch.setattr(runner, "_run_cli", missing)
    result = runner.run_pytest_sandbox(tmp_path)
    assert result.status == "unavailable"


def test_snapshot_file_limit_is_enforced(tmp_path, monkeypatch):
    for i in range(runner._MAX_SNAPSHOT_FILES + 1):
        (tmp_path / f"f{i}.txt").touch()
    with pytest.raises(ValueError, match="5,000-file"):
        with runner._sanitized_snapshot(tmp_path):
            pass
