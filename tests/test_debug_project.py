
from app import devpilot


def test_debug_project_reports_when_no_relevant_files_are_found(
    monkeypatch,
):
    # Simulate a project search that finds no relevant code.
    monkeypatch.setattr(
        devpilot,
        "search_code",
        lambda query: "No matches found for: " + query,
    )

    monkeypatch.setattr(
        devpilot,
        "run_tests",
        lambda: "Exit code: 0\n\n7 passed",
    )

    report = devpilot.debug_project(
        "Investigate a nonexistent imaginary failure"
    )

    assert "No relevant application files were identified." in report
    assert "Do not claim a confirmed root cause." in report


def test_debug_project_includes_failing_test_results(monkeypatch):
    monkeypatch.setattr(
        devpilot,
        "search_code",
        lambda query: (
            "app/auth.py:12: def authenticate_user():"
        ),
    )
    monkeypatch.setattr(
        devpilot,
        "read_file",
        lambda file_path: (
            "def authenticate_user():\n"
            "    raise RuntimeError('authentication failed')"
        ),
    )
    monkeypatch.setattr(
        devpilot,
        "run_tests",
        lambda: "Exit code: 1\n\n2 failed, 5 passed",
    )

    report = devpilot.debug_project(
        "Debug the authentication failure"
    )

    assert "SOURCE CODE EVIDENCE" in report
    assert "TEST RESULTS" in report
    assert "Exit code: 1" in report
    assert "2 failed, 5 passed" in report


def test_debug_project_reports_source_read_failure(monkeypatch):
    monkeypatch.setattr(
        devpilot,
        "search_code",
        lambda query: "app/auth.py:12: authentication failed",
    )
    monkeypatch.setattr(
        devpilot,
        "read_file",
        lambda file_path: (
            "Unable to read file: simulated permission error"
        ),
    )
    monkeypatch.setattr(
        devpilot,
        "run_tests",
        lambda: "Exit code: 0\n\n7 passed",
    )

    report = devpilot.debug_project(
        "Debug the authentication failure"
    )

    assert "SOURCE CODE EVIDENCE" in report
    assert "Unable to read file:" in report
    assert "simulated permission error" in report
    assert "Exit code: 0" in report
