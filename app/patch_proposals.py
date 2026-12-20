from __future__ import annotations
import json
import ast
import difflib
import os
import subprocess
import sys
import tempfile
import hashlib
import secrets
import time
import shutil
import fnmatch
from datetime import datetime
from threading import Lock
from pathlib import Path

import ollama

PROJECT_ROOT = Path(__file__).resolve().parents[1]

def _project_root() -> Path:
    try:
        from app.projects.execution_context import get_execution_root
    except ImportError:
        from projects.execution_context import get_execution_root
    return get_execution_root(PROJECT_ROOT)
MODEL_NAME = "qwen2.5-coder:7b"
TEST_TIMEOUT_SECONDS = 120
MAX_SOURCE_BYTES = 500_000

# Pending proposals are held in memory, never in the source file.
_PENDING_PATCHES: dict[str, dict] = {}
_PENDING_PATCHES_LOCK = Lock()

# Proposals expire after five minutes.
PATCH_APPROVAL_TTL_SECONDS = 300



def get_safe_target(file_path: str, project_root: Path | None = None) -> Path:
    """Resolve a project-relative file and reject unsafe targets."""
    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("A non-empty project-relative file path is required.")
    requested = Path(file_path)
    if requested.is_absolute():
        raise ValueError("Absolute paths are not allowed.")

    root = Path(project_root or _project_root()).resolve()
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


_STAGING_EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".next",
    "dist",
    "build",
    "coverage",
    "htmlcov",
    ".devpilot",
    "backups",
}

_STAGING_EXCLUDED_FILES = {
    ".env",
}

_STAGING_EXCLUDED_SUFFIXES = (
    ".pyc",
    ".pyo",
    ".log",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".zip",
)

_STAGING_EXCLUDED_PATTERNS = (
    "*.bak",
    "*.backup",
    "*.backup_*",
    "*.backup.*",
    "*.devpilot.bak",
    "*.tmp",
    "*day2-backup*",
    "*phase2-backup*",
    "*openai-backup*",
)


def _is_staging_excluded(relative_path: Path, is_directory: bool) -> bool:
    """Apply explicit staging exclusions independently of .gitignore."""
    parts = relative_path.parts
    name = relative_path.name

    if is_directory and name in _STAGING_EXCLUDED_DIRS:
        return True

    if any(part in _STAGING_EXCLUDED_DIRS for part in parts):
        return True

    if name in _STAGING_EXCLUDED_FILES:
        return True

    if name.startswith(".env.") and name != ".env.example":
        return True

    if name.endswith(_STAGING_EXCLUDED_SUFFIXES):
        return True

    if any(fnmatch.fnmatch(name, pattern) for pattern in _STAGING_EXCLUDED_PATTERNS):
        return True

    return False


def _copy_project_to_staging(project_root: Path, staging_root: Path) -> None:
    """Copy regular project files without following symbolic links."""
    root = project_root.resolve(strict=True)
    destination = staging_root.resolve()

    if not root.is_dir():
        raise ValueError("Project workspace must be a directory.")

    if destination == root or root in destination.parents:
        raise ValueError("Staging directory cannot be inside the source workspace.")

    for current, directories, filenames in os.walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        current_path = Path(current)
        relative_directory = current_path.relative_to(root)
        safe_directories = []

        for name in directories:
            source = current_path / name
            relative = relative_directory / name

            # Never traverse a symlink, junction, or excluded directory.
            if source.is_symlink() or _is_staging_excluded(relative, True):
                continue

            safe_directories.append(name)

        directories[:] = safe_directories

        target_directory = destination / relative_directory
        target_directory.mkdir(parents=True, exist_ok=True)

        for name in filenames:
            source = current_path / name
            relative = relative_directory / name

            if source.is_symlink() or _is_staging_excluded(relative, False):
                continue

            if not source.is_file():
                continue

            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)

            shutil.copy2(source, target, follow_symlinks=False)

    # The staging tree must not contain symbolic links.
    for current, directories, filenames in os.walk(
        destination,
        followlinks=False,
    ):
        for name in directories + filenames:
            candidate = Path(current) / name
            if candidate.is_symlink():
                raise ValueError("Staging copy unexpectedly contains a symbolic link.")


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


def apply_structured_edits(original: str, response: str) -> str:
    """Apply exact, unambiguous model-proposed edits in memory."""
    if not isinstance(response, str):
        raise ValueError("Patch response must be text.")

    content = response.strip()

    # Permit one surrounding JSON Markdown fence.
    if content.startswith("```"):
        lines = content.splitlines()
        if len(lines) < 3 or lines[-1].strip() != "```":
            raise ValueError("Malformed JSON response fence.")
        if lines[0].strip().lower() not in ("```json", "```"):
            raise ValueError("Unexpected response format.")
        content = "\n".join(lines[1:-1]).strip()

    try:
        payload = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid structured patch JSON: {exc.msg} at line {exc.lineno}."
        ) from exc

    if not isinstance(payload, dict) or set(payload) != {"edits"}:
        raise ValueError("Patch response must contain only an 'edits' array.")

    edits = payload["edits"]
    if not isinstance(edits, list) or not edits:
        raise ValueError("Patch response contains no edits.")

    if len(edits) > 20:
        raise ValueError("Too many edits in one proposal.")

    spans = []

    for index, edit in enumerate(edits):
        if not isinstance(edit, dict):
            raise ValueError(f"Edit {index + 1} must be an object.")

        if not {"old_text", "new_text", "reason"}.issubset(edit):
            raise ValueError(
                f"Edit {index + 1} must contain old_text, new_text and reason."
            )

        old_text = edit["old_text"]
        new_text = edit["new_text"]
        reason = edit["reason"]

        if not all(isinstance(value, str) for value in (
            old_text, new_text, reason
        )):
            raise ValueError(f"Edit {index + 1} fields must be strings.")

        if not old_text.strip():
            raise ValueError(f"Edit {index + 1} has empty old_text.")

        if not reason.strip():
            raise ValueError(f"Edit {index + 1} has no explanation.")

        if old_text == new_text:
            raise ValueError(f"Edit {index + 1} makes no change.")

        first = original.find(old_text)
        if first < 0:
            raise ValueError(
                f"Edit {index + 1} could not find its exact original text."
            )

        if original.find(old_text, first + 1) >= 0:
            raise ValueError(
                f"Edit {index + 1} is ambiguous: original text occurs more "
                "than once."
            )

        spans.append((first, first + len(old_text), new_text))

    # Reject overlapping edits before applying anything.
    ordered = sorted(spans, key=lambda item: item[0])

    for previous, current in zip(ordered, ordered[1:]):
        if previous[1] > current[0]:
            raise ValueError("Overlapping edits are not allowed.")

    result = original

    # Reverse order keeps original offsets valid.
    for start, end, replacement in reversed(ordered):
        result = result[:start] + replacement + result[end:]

    if len(result.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError("Edited source exceeds the maximum file size.")

    return result


def _structured_patch_prompt(original: str, issue: str) -> str:
    """Build a constrained prompt for targeted source edits."""
    return (
        "You are a careful software engineer. Propose only the smallest "
        "necessary changes to fix the reported issue.\n\n"
        "Return exactly one JSON object with this schema:\n"
        '{"edits":[{"old_text":"exact source text","new_text":'
        '"replacement source text","reason":"brief explanation"}]}\n\n'
        "Rules:\n"
        "- old_text must be copied exactly from the supplied source.\n"
        "- Every old_text must occur exactly once in the original source.\n"
        "- Keep each edit as small as reasonably possible.\n"
        "- Do not modify unrelated code.\n"
        "- Do not include Markdown fences or explanations outside JSON.\n"
        "- Do not return a complete replacement file.\n"
        "- If no safe change can be identified, return "
        '{"edits":[]}.\n\n'
        f"Reported issue:\n{issue}\n\n"
        f"Original source:\n{original}"
    )



def generate_proposed_content(original: str, issue: str) -> str:
    """Generate targeted edits and apply them to an in-memory copy."""
    from dotenv import load_dotenv

    load_dotenv()

    provider = os.getenv("DEV_PILOT_PROVIDER", "ollama").strip().lower()
    prompt = _structured_patch_prompt(original, issue)

    if provider == "gemini":
        try:
            from app.gemini_provider import generate_gemini_patch
        except ImportError:
            from gemini_provider import generate_gemini_patch

        response = generate_gemini_patch(original, issue)

    elif provider == "ollama":
        result = ollama.chat(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Return only the requested structured JSON patch. "
                        "Never return a complete replacement file."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            options={"temperature": 0},
            format="json",
        )

        try:
            response = result["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise ValueError(
                "Ollama returned an unexpected patch response."
            ) from exc

    else:
        raise ValueError(
            f"Unsupported patch-generation provider: {provider!r}."
        )

    return apply_structured_edits(original, response)


def prepare_patch_data(
    file_path: str,
    issue: str,
    session_id: str,
    *,
    user_id: str | None = None,
    execution_context=None,
    db=None,
) -> dict:
    """Prepare a validated proposal without modifying the target file.

    ``user_id`` is supplied by authenticated API routes. It remains optional
    so existing local-only callers and CLI workflows keep working.
    """
    if execution_context is not None and (execution_context.user_id != user_id):
        raise ValueError("Execution context does not match the authenticated user.")
    root = execution_context.workspace_root if execution_context is not None else _project_root()
    target = get_safe_target(file_path, root)
    original = _read_utf8(target)
    proposed = generate_proposed_content(original, issue)

    rejection = validate_proposed_content(
        original, proposed, file_path, issue
    )
    if rejection:
        raise ValueError(rejection)

    diff = _build_diff(original, proposed, file_path)
    if not diff.strip():
        raise ValueError("Rejected: no meaningful diff was generated.")

    token = secrets.token_urlsafe(32)
    proposal = {
        "file_path": file_path,
        "original": original,
        "proposed": proposed,
        "diff": diff,
        "session_id": session_id,
        "user_id": user_id,
        "project_id": getattr(execution_context, "project_id", None),
        "workspace_root": str(root),
        "workspace_key": getattr(execution_context, "workspace_key", None),
        "issue": issue,
        "target_hash": hashlib.sha256(
            original.encode("utf-8")
        ).hexdigest(),
        "expires_at": time.time() + PATCH_APPROVAL_TTL_SECONDS,
    }

    if db is not None and user_id and proposal.get("project_id") and proposal.get("workspace_key"):
        from app.scalability.patch_store import store_pending_patch
        store_pending_patch(db, token, proposal)
    else:
        with _PENDING_PATCHES_LOCK:
            _PENDING_PATCHES[token] = proposal

    return {
        "proposal_id": token,
        "file_path": file_path,
        "diff": diff,
        "expires_in_seconds": PATCH_APPROVAL_TTL_SECONDS,
    }


def cancel_patch_data(
    proposal_id: str,
    session_id: str,
    *,
    user_id: str | None = None,
    execution_context=None,
    db=None,
) -> bool:
    """Cancel a pending proposal only for its owning user and session."""
    if db is not None and execution_context is not None and user_id:
        from app.scalability.patch_store import cancel_pending_patch
        return cancel_pending_patch(
            db, proposal_id, session_id, user_id,
            execution_context.project_id, execution_context.workspace_key,
        )

    with _PENDING_PATCHES_LOCK:
        proposal = _PENDING_PATCHES.get(proposal_id)
        if (
            proposal is None
            or proposal["session_id"] != session_id
            or proposal.get("user_id") != user_id
            or (execution_context is not None and (proposal.get("project_id") != execution_context.project_id or proposal.get("workspace_key") != execution_context.workspace_key))
        ):
            return False
        del _PENDING_PATCHES[proposal_id]
        return True


def apply_approved_patch_data(
    proposal_id: str,
    session_id: str,
    *,
    user_id: str | None = None,
    execution_context=None,
    db=None,
) -> str:
    """Apply the exact pending proposal after owner-verified approval."""
    # Check and consume the proposal atomically. A different user or session
    # cannot consume it, and concurrent approvals cannot both apply it.
    if db is not None and execution_context is not None and user_id:
        from app.scalability.patch_store import take_pending_patch
        proposal = take_pending_patch(
            db, proposal_id, session_id, user_id,
            execution_context.project_id, execution_context.workspace_key,
        )
        if proposal is None:
            raise ValueError("Proposal not found or not authorized.")
    else:
        with _PENDING_PATCHES_LOCK:
            proposal = _PENDING_PATCHES.get(proposal_id)
            if (
                proposal is None
                or proposal["session_id"] != session_id
                or proposal.get("user_id") != user_id
                or (execution_context is not None and (proposal.get("project_id") != execution_context.project_id or proposal.get("workspace_key") != execution_context.workspace_key))
            ):
                raise ValueError("Proposal not found or not authorized.")
            del _PENDING_PATCHES[proposal_id]

    if time.time() > proposal["expires_at"]:
        raise ValueError("Proposal expired. Generate a new proposal.")

    file_path = proposal["file_path"]
    root = Path(proposal.get("workspace_root") or (execution_context.workspace_root if execution_context else _project_root())).resolve()
    if execution_context is not None and root != execution_context.workspace_root:
        raise ValueError("Proposal workspace no longer matches the selected project.")
    target = get_safe_target(file_path, root)
    original = proposal["original"]
    proposed = proposal["proposed"]

    current = _read_utf8(target)
    current_hash = hashlib.sha256(
        current.encode("utf-8")
    ).hexdigest()

    if current_hash != proposal["target_hash"]:
        raise ValueError(
            "The original file changed after the proposal. "
            "Generate a new proposal."
        )

    rejection = validate_proposed_content(
        original, proposed, file_path, proposal["issue"]
    )
    if rejection:
        raise ValueError(rejection)

    # Reuse the existing backup/apply/test/rollback safeguards.
    return _apply_validated_patch(target, original, proposed, project_root=root)


def create_patch_proposal(file_path: str, issue: str) -> str:
    """Generate and display a diff without modifying the original file."""
    try:
        target = get_safe_target(file_path, _project_root())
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




def _apply_validated_patch(
    target: Path,
    original: str,
    proposed: str,
    *,
    project_root: Path | None = None,
) -> str:
    """Test a staged patch before atomically applying it to the real workspace."""

    root = Path(project_root or _project_root()).resolve(strict=True)
    target = target.resolve(strict=True)

    try:
        relative_target = target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Patch target is outside the project workspace.") from exc

    if target.is_symlink() or not target.is_file():
        raise ValueError("Patch target must be a regular, non-symbolic-link file.")

    # Refuse to test or apply if the source has already changed.
    current = _read_utf8(target)

    if current != original:
        raise ValueError(
            "The original file changed before staged testing. "
            "Generate a new proposal."
        )

    backup = target.with_name(target.name + ".devpilot.bak")

    if backup.exists() or backup.is_symlink():
        raise ValueError(
            f"backup already exists at {backup.name}. "
            "Preserve it and resolve the backup before retrying."
        )

    # Keep staging outside the actual project workspace.
    staging_parent = Path(tempfile.gettempdir()).resolve()

    if staging_parent == root or root in staging_parent.parents:
        raise ValueError(
            "The system temporary directory must be outside the project workspace."
        )

    try:
        with tempfile.TemporaryDirectory(
            prefix="inginitron-patch-stage-",
            dir=str(staging_parent),
        ) as temporary_directory:

            staging_root = Path(temporary_directory) / "workspace"
            staging_root.mkdir()

            _copy_project_to_staging(root, staging_root)

            staged_target = staging_root / relative_target

            if not staged_target.is_file() or staged_target.is_symlink():
                raise RuntimeError(
                    "The target file was not safely copied into staging."
                )

            # Modify only the staged copy.
            staged_target.write_text(proposed, encoding="utf-8")

            try:
                from app.sandbox import run_pytest_sandbox
            except ImportError:
                from sandbox import run_pytest_sandbox

            sandbox_result = run_pytest_sandbox(staging_root)

            if sandbox_result.status != "passed":
                raise RuntimeError(
                    "Staged tests failed. Original workspace was not modified: "
                    f"{sandbox_result.status}; {sandbox_result.message}\n"
                    f"{sandbox_result.stdout}\n"
                    f"{sandbox_result.stderr}"
                )

        # Staging cleanup has completed. Recheck the actual target.
        current = _read_utf8(target)

        if current != original:
            raise ValueError(
                "The original file changed during staged testing. "
                "The staged patch was not applied."
            )

        if backup.exists() or backup.is_symlink():
            raise ValueError(
                f"Backup appeared during testing: {backup.name}. "
                "No changes applied."
            )

        # Create the exclusive original backup only after tests pass.
        try:
            with backup.open("x", encoding="utf-8", newline="") as backup_file:
                backup_file.write(original)
                backup_file.flush()
                os.fsync(backup_file.fileno())
        except OSError as exc:
            raise RuntimeError(
                f"Could not create backup; no changes applied: {exc}"
            ) from exc

        temporary_path = None

        try:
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

            os.chmod(temporary_path, target.stat().st_mode)

            # Final content check immediately before atomic replacement.
            if _read_utf8(target) != original:
                raise RuntimeError(
                    "Target changed immediately before application. "
                    "The original backup has been retained."
                )

            os.replace(temporary_path, target)
            temporary_path = None

        except Exception as exc:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

            raise RuntimeError(
                f"Could not safely apply staged patch: {exc}. "
                f"Original backup retained at {backup.name}."
            ) from exc

    except Exception:
        raise

    return (
        "SUCCESS: staged sandbox tests passed and patch was applied. "
        f"Original backup retained at {backup.name}."
    )




def propose_and_apply(file_path: str, issue: str) -> str:
    """
    Generate and validate a proposal, request explicit approval, and apply it
    through the shared backup/apply/sandbox-test/rollback implementation.
    """
    try:
        root = _project_root()
        target = get_safe_target(file_path, root)
        original = _read_utf8(target)
    except Exception as exc:
        return f"Rejected: {exc}"

    try:
        proposed = generate_proposed_content(original, issue)
    except Exception as exc:
        return f"Patch generation failed: {exc}"

    rejection = validate_proposed_content(
        original, proposed, file_path, issue
    )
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
        current_root = _project_root()
        current_target = get_safe_target(file_path, current_root)

        if current_target != target:
            return "Rejected: the target path changed during review."

        if _read_utf8(target) != original:
            return (
                "Rejected: the file changed during review. "
                "Generate a new proposal."
            )
    except Exception as exc:
        return f"Rejected: could not recheck the file: {exc}"

    print(
        f"\nApplying patch to {file_path}. "
        "A backup will be retained."
    )
    print("Running tests...")

    # Keep one implementation of backup, atomic replacement, sandbox testing,
    # and rollback so CLI and approval workflows behave consistently.
    try:
        result = _apply_validated_patch(
            target,
            original,
            proposed,
            project_root=current_root,
        )
    except Exception as exc:
        # _apply_validated_patch performs rollback before raising. Return its
        # original message unchanged so callers can identify "Tests failed".
        return str(exc)

    print(result)
    return result
