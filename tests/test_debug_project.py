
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
