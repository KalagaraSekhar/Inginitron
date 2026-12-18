
from types import SimpleNamespace

from app import patch_proposals as patches


def prepare_patch_test(tmp_path, monkeypatch):
    """Create an isolated target file and a deterministic proposal."""
    monkeypatch.setattr(patches, "PROJECT_ROOT", tmp_path)

    target = tmp_path / "demo.py"
    original = "VALUE = 1\n"
    proposed = "VALUE = 2\n"

    target.write_text(original, encoding="utf-8")

    monkeypatch.setattr(
        patches,
        "generate_proposed_content",
        lambda original, issue: proposed,
    )

    return target, original, proposed


def test_cancelled_approval_does_not_modify_file(
    tmp_path, monkeypatch
):
    target, original, _ = prepare_patch_test(
        tmp_path, monkeypatch
    )
    monkeypatch.setattr("builtins.input", lambda _: "NO")

    result = patches.propose_and_apply(
        "demo.py", "Update the value"
    )

    assert "Cancelled" in result
    assert target.read_text(encoding="utf-8") == original
    assert not target.with_name(
        "demo.py.devpilot.bak"
    ).exists()


def test_approved_patch_creates_backup_and_applies(
    tmp_path, monkeypatch
):
    target, original, proposed = prepare_patch_test(
        tmp_path, monkeypatch
    )
    monkeypatch.setattr("builtins.input", lambda _: "YES")
    monkeypatch.setattr(
    "app.sandbox.run_pytest_sandbox",
    lambda *args, **kwargs: SimpleNamespace(
        status="passed",
        returncode=0,
        stdout="2 passed",
        stderr="",
        message="Sandbox tests passed",
    ),
)

    result = patches.propose_and_apply(
        "demo.py", "Update the value"
    )

    backup = target.with_name("demo.py.devpilot.bak")

    assert "SUCCESS" in result
    assert target.read_text(encoding="utf-8") == proposed
    assert backup.read_text(encoding="utf-8") == original


def test_failed_staged_tests_leave_original_unchanged_without_backup(
    tmp_path, monkeypatch
):
    target, original, _ = prepare_patch_test(
        tmp_path, monkeypatch
    )

    monkeypatch.setattr("builtins.input", lambda _: "YES")

    monkeypatch.setattr(
        "app.sandbox.run_pytest_sandbox",
        lambda *args, **kwargs: SimpleNamespace(
            status="failed",
            returncode=1,
            stdout="1 failed",
            stderr="",
            message="Sandbox tests failed",
        ),
    )

    result = patches.propose_and_apply(
        "demo.py", "Update the value"
    )

    backup = target.with_name("demo.py.devpilot.bak")

    assert "Staged tests failed" in result
    assert "Original workspace was not modified" in result
    assert target.read_text(encoding="utf-8") == original
    assert not backup.exists()


def test_existing_backup_is_not_overwritten(
    tmp_path, monkeypatch
):
    target, original, _ = prepare_patch_test(
        tmp_path, monkeypatch
    )
    backup = target.with_name("demo.py.devpilot.bak")
    backup.write_text("PRESERVE THIS BACKUP\n", encoding="utf-8")

    monkeypatch.setattr("builtins.input", lambda _: "YES")

    result = patches.propose_and_apply(
        "demo.py", "Update the value"
    )

    assert "backup already exists" in result
    assert target.read_text(encoding="utf-8") == original
    assert backup.read_text(encoding="utf-8") == (
        "PRESERVE THIS BACKUP\n"
    )
