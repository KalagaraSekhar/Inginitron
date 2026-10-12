from __future__ import annotations

import ast
import difflib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import ollama

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = "qwen2.5-coder:7b"
TEST_TIMEOUT_SECONDS = 120
MAX_SOURCE_BYTES = 500_000


def get_safe_target(file_path: str) -> Path:
    """Resolve a project-relative file and reject unsafe targets."""
    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("A non-empty project-relative file path is required.")
    requested = Path(file_path)
    if requested.is_absolute():
        raise ValueError("Absolute paths are not allowed.")

    root = PROJECT_ROOT.resolve()
    unresolved = root / requested
    if unresolved.is_symlink():
        raise ValueError("Symbolic links are not allowed.")

    target = unresolved.resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("The requested path is outside the project.") from exc

    if not target.exists() or not target.is_file():
        raise ValueError(f"File does not exist: {file_path}")
    if target.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError("The source file is too large to patch safely.")
    return target


def _read_utf8(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Could not read UTF-8 source file: {exc}") from exc


def clean_model_output(content: str) -> str:
    """Remove one surrounding Markdown fence and normalize the final newline."""
    if not isinstance(content, str):
        raise ValueError("The model did not return text.")
    proposed = content.strip()
    lines = proposed.splitlines()
    if (
        len(lines) >= 2
        and lines[0].strip().startswith("```")
        and lines[-1].strip() == "```"
    ):
        proposed = "\n".join(lines[1:-1]).strip()
    if not proposed:
        raise ValueError("The model returned an empty proposal.")
    return proposed.rstrip() + "\n"


def validate_proposed_content(
    original: str, proposed: str, file_path: str, issue: str
) -> str | None:
    """
    Validate basic safety and meaningful-change requirements.
    Returns None when basic checks pass, or a rejection message otherwise.
    These checks cannot prove that a change fixes the reported issue.
    """
    if not isinstance(original, str) or not isinstance(proposed, str):
        return "Rejected: source and proposal must both be text."
    if not issue or not issue.strip():
        return "Rejected: provide a specific issue before generating a patch."
    if not proposed.strip():
        return "Rejected: the proposed file is empty."
    if proposed == original:
        return "Rejected: no changes were proposed."
    if len(proposed.encode("utf-8")) > MAX_SOURCE_BYTES:
        return "Rejected: the proposed file is too large."
    if "\x00" in proposed:
        return "Rejected: the proposal contains a null character."

    first_line = proposed.lstrip().splitlines()[0].strip()
    if first_line.startswith(("diff --git ", "+++ ", "--- ")):
        return (
            "Rejected: the model returned a diff instead of a complete source "
            "file. Generate a complete replacement file."
        )

    if Path(file_path).suffix.lower() == ".py":
        try:
            original_tree = ast.parse(original, filename=file_path)
        except SyntaxError as exc:
            return (
                "Rejected: the original Python file already has a syntax "
                f"error at line {exc.lineno}: {exc.msg}. Review the source first."
            )
        try:
            proposed_tree = ast.parse(proposed, filename=file_path)
            compile(proposed_tree, file_path, "exec")
        except SyntaxError as exc:
            return (
                "Rejected: proposed Python has a syntax error at "
                f"line {exc.lineno}: {exc.msg}"
            )
        if ast.dump(original_tree, include_attributes=False) == ast.dump(
            proposed_tree, include_attributes=False
        ):
            return (
                "Rejected: the proposed Python has the same abstract syntax "
                "tree as the original. It changes no executable Python structure."
            )

    diff_lines = list(
        difflib.unified_diff(
            original.splitlines(),
            proposed.splitlines(),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path} (proposed)",
            lineterm="",
        )
    )
    changed = [
        line for line in diff_lines
        if (line.startswith("+") or line.startswith("-"))
        and not line.startswith(("+++", "---"))
    ]
    if not changed:
        return "Rejected: the proposal contains no meaningful line changes."

    removed = [line[1:].strip() for line in changed if line.startswith("-")]
    added = [line[1:].strip() for line in changed if line.startswith("+")]
    if removed and added and sorted(removed) == sorted(added):
        return (
            "Rejected: changed lines are equivalent to removed lines. "
            "The proposal does not make a meaningful source change."
        )
    return None


def _build_diff(original: str, proposed: str, file_path: str) -> str:
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path} (proposed)",
        )
    )


def generate_proposed_content(original: str, issue: str) -> str:
    """Ask Ollama for a complete replacement without writing it."""
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a careful software engineer. Fix only the reported "
                    "issue in the supplied source file. Return the COMPLETE "
                    "corrected source file, not a diff. Do not use Markdown "
                    "fences or explanations. Preserve unrelated behavior. Do "
                    "not invent files, dependencies, or APIs. Reason from the "
                    "actual source and issue. If the source already appears "
                    "correct for the reported issue, return it unchanged."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Reported issue:\n{issue}\n\n"
                    f"Original source file:\n{original}\n\n"
                    "Return the complete proposed source file only."
                ),
            },
        ],
        options={"temperature": 0},
    )
    try:
        content = response["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise ValueError("Ollama returned an unexpected response.") from exc
    return clean_model_output(content)


def create_patch_proposal(file_path: str, issue: str) -> str:
    """Generate and display a diff without modifying the original file."""
    try:
        target = get_safe_target(file_path)
        original = _read_utf8(target)
        proposed = generate_proposed_content(original, issue)
        rejection = validate_proposed_content(original, proposed, file_path, issue)
        if rejection:
            return rejection
        diff = _build_diff(original, proposed, file_path)
        if not diff.strip():
            return "Rejected: no meaningful diff was generated."
        return (
            "PROPOSED PATCH — NOT APPLIED\n"
            "Review this diff before approving any change.\n\n" + diff
        )
    except Exception as exc:
        return f"Could not create proposal: {exc}"


def propose_and_apply(file_path: str, issue: str) -> str:
    """
    Generate and validate a proposal, request explicit approval, back up the
    original, apply the replacement, run tests, and restore on test failure.
    """
    try:
        target = get_safe_target(file_path)
        original = _read_utf8(target)
    except Exception as exc:
        return f"Rejected: {exc}"

    try:
        proposed = generate_proposed_content(original, issue)
    except Exception as exc:
        return f"Patch generation failed: {exc}"

    rejection = validate_proposed_content(original, proposed, file_path, issue)
    if rejection:
        return rejection

    diff = _build_diff(original, proposed, file_path)
    if not diff.strip():
        return "Rejected: no meaningful diff was generated."

    print("\nPROPOSED PATCH — NOT APPLIED\n")
    print(diff)
    try:
        approval = input(
            "\nType YES to apply this patch and run tests. "
            "Anything else cancels: "
        ).strip()
    except (EOFError, KeyboardInterrupt):
        return "Cancelled. No files were changed."
    if approval != "YES":
        return "Cancelled. No files were changed."

    # Re-check the path and contents after human review.
    try:
        current_target = get_safe_target(file_path)
        if current_target != target:
            return "Rejected: the target path changed during review."
        if _read_utf8(target) != original:
            return "Rejected: the file changed during review. Generate a new proposal."
    except Exception as exc:
        return f"Rejected: could not recheck the file: {exc}"

    backup = target.with_name(target.name + ".devpilot.bak")
    if backup.exists() or backup.is_symlink():
        return (
            f"Rejected: backup already exists at {backup.name}. "
            "Preserve it and resolve the backup before retrying."
        )
    try:
        with backup.open("x", encoding="utf-8", newline="") as backup_file:
            backup_file.write(original)
    except OSError as exc:
        return f"Could not create backup; no changes applied: {exc}"

    temporary_path = None
    try:
        # Atomic replacement prevents a partially written source file.
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=target.parent,
            prefix=f".{target.name}.devpilot-",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            temporary_path = Path(temp_file.name)
            temp_file.write(proposed)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temporary_path, target)
    except OSError as exc:
        try:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
            target.write_text(original, encoding="utf-8")
            return (
                f"Could not apply patch: {exc}. Original restored; "
                f"backup retained at {backup.name}."
            )
        except OSError:
            return (
                f"CRITICAL: writing failed ({exc}) and automatic restoration "
                f"failed. Restore the original manually from {backup.name}."
            )

    print(f"\nPatch applied. Backup created: {backup.name}")
    print("Running tests...")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=TEST_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        try:
            target.write_text(original, encoding="utf-8")
            return (
                f"Test execution failed: {exc}\nOriginal file restored. "
                f"Backup retained at {backup.name}."
            )
        except OSError:
            return (
                f"CRITICAL: test execution failed ({exc}) and automatic "
                f"restoration failed. Restore {backup.name} manually."
            )

    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    if result.returncode != 0:
        try:
            target.write_text(original, encoding="utf-8")
            return (
                "Tests failed. The original file has been restored. "
                f"Backup retained at {backup.name}."
            )
        except OSError:
            return (
                "CRITICAL: tests failed and automatic restoration failed. "
                f"Restore the original from {backup.name} immediately."
            )

    return (
        "SUCCESS: patch applied and all tests passed. "
        f"Original backup retained at {backup.name}."
    )
