from __future__ import annotations

from .quality import analyze_code_quality
from .security import scan_security_patterns
from .testing import analyze_test_mapping


def run_quality_review(project_root: str) -> dict:
    return {
        "quality": analyze_code_quality(project_root),
        "security": scan_security_patterns(project_root),
        "testing": analyze_test_mapping(project_root),
        "review_scope": (
            "Read-only static review of Python files. No code is executed or modified. "
            "Security results are pattern indicators; test mapping is not runtime coverage."
        ),
    }


def format_quality_review(result: dict) -> str:
    q, s, t = result["quality"], result["security"], result["testing"]
    lines = [
        "DEVPILOT ENGINEERING REVIEW",
        "",
        "CODE QUALITY",
        f"- {len(q['findings'])} quality findings across {q['files_analyzed']} files.",
        "",
        "SECURITY PATTERNS",
        f"- {len(s['findings'])} potential security findings across {s['files_analyzed']} files.",
        "",
        "TEST MAPPING",
        f"- {t['test_files']} test files and {t['test_functions']} test functions discovered.",
        f"- {len(t['unmatched_source_files'])} source files lack a conventional matching test filename.",
        "",
        "DETAILS",
    ]
    for section in (q, s):
        for finding in section["findings"][:75]:
            lines.append(
                f"- [{finding['severity'].upper()}] {finding['file']}:{finding['line']} "
                f"{finding.get('symbol', '')} — {finding['rule']}: {finding['message']}"
            )
    lines.append(result["review_scope"])
    return "\n".join(lines)
