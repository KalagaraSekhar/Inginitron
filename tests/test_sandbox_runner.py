
from pathlib import Path
import io
import subprocess

import pytest

from app.sandbox.runner import SandboxConfig, run_pytest_sandbox


class FakeProcess:
    """Simulate a Docker process without launching Docker."""

    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = io.StringIO(stdout)
        self.stderr = io.StringIO(stderr)
        self.killed = False
        self.wait_calls = 0

    def wait(self, timeout=None):
        self.wait_calls += 1
        return self.returncode

    def kill(self):
        self.killed = True


def test_config_rejects_invalid_image():
    with pytest.raises(ValueError):
        SandboxConfig(image="bad image; whoami")


def test_config_rejects_unbounded_timeout():
    with pytest.raises(ValueError):
        SandboxConfig(timeout_seconds=99999)


def test_nonexistent_project_path_returns_error(tmp_path):
    result = run_pytest_sandbox(tmp_path / "missing")

    assert result.status == "error"
    assert "Invalid project path" in result.message


def test_file_path_is_rejected(tmp_path):
    file_path = tmp_path / "file.txt"
    file_path.write_text("x")

    result = run_pytest_sandbox(file_path)

    assert result.status == "error"
    assert "not a directory" in result.message


def test_docker_command_is_fixed_and_hardened(tmp_path, monkeypatch):
    calls = {}

    def fake_popen(command, **kwargs):
        calls["command"] = command
        calls["kwargs"] = kwargs

        return FakeProcess(
            returncode=0,
            stdout="2 passed",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    result = run_pytest_sandbox(tmp_path)

    cmd = calls["command"]
    kwargs = calls["kwargs"]

    assert result.status == "passed"
    assert result.returncode == 0

    # No shell execution.
    assert kwargs["shell"] is False

    # Output streams must be captured.
    assert kwargs["stdout"] == subprocess.PIPE
    assert kwargs["stderr"] == subprocess.PIPE
    assert kwargs["text"] is True

    # Verify the fixed Docker command and security controls.
    assert cmd[0] == "docker"
    assert "--network" in cmd
    assert cmd[cmd.index("--network") + 1] == "none"

    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd

    assert "--pids-limit" in cmd
    assert "--memory" in cmd
    assert "--cpus" in cmd
    assert "--mount" in cmd
    assert "--user" in cmd
    assert "--tmpfs" in cmd

    # The container must not receive arbitrary commands.
    assert cmd[-6:] == [
        "python",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
    ]


def test_nonzero_exit_is_failed(tmp_path, monkeypatch):
    def fake_popen(command, **kwargs):
        return FakeProcess(
            returncode=2,
            stdout="",
            stderr="failed",
        )

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    result = run_pytest_sandbox(tmp_path)

    assert result.status == "failed"
    assert result.returncode == 2
    assert result.stderr == "failed"


def test_missing_docker_is_unavailable(tmp_path, monkeypatch):
    def raise_missing(*args, **kwargs):
        raise FileNotFoundError("Docker executable not found")

    monkeypatch.setattr(subprocess, "Popen", raise_missing)

    result = run_pytest_sandbox(tmp_path)

    assert result.status == "unavailable"
    assert result.returncode is None
    assert "Docker CLI was not found" in result.message


def test_timeout_is_reported(tmp_path, monkeypatch):
    processes = []

    class TimeoutProcess(FakeProcess):
        def wait(self, timeout=None):
            self.wait_calls += 1

            if self.wait_calls == 1:
                raise subprocess.TimeoutExpired(
                    ["docker", "run"],
                    timeout,
                    output=b"partial",
                    stderr=b"waiting",
                )

            return -9

    def fake_popen(command, **kwargs):
        process = TimeoutProcess(
            returncode=-9,
            stdout="partial",
            stderr="waiting",
        )
        processes.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    result = run_pytest_sandbox(
        tmp_path,
        SandboxConfig(timeout_seconds=10),
    )

    assert result.status == "timeout"
    assert result.returncode is None
    assert "time limit" in result.message
    assert processes[0].killed is True


def test_user_input_is_not_forwarded_as_command(tmp_path, monkeypatch):
    captured = {}

    def fake_popen(command, **kwargs):
        captured["command"] = command
        return FakeProcess(returncode=0)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    run_pytest_sandbox(tmp_path)

    command = captured["command"]

    assert "pytest" in command
    assert "user_input" not in command
    assert all(isinstance(part, str) for part in command)

    # The command must always execute the fixed pytest entry point.
    assert command[-6:] == [
        "python",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
    ]
