"""Strict extraction of bounded, regular-file-only project snapshots."""
from __future__ import annotations

import io
import tarfile
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_EXPANDED_BYTES = 250 * 1024 * 1024
MAX_FILES = 5000
IGNORED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".tox", "dist", "build", ".next",
    ".aws", ".ssh", ".azure", ".kube", ".gnupg", ".docker",
}
SECRET_NAMES = {
    ".env", "id_rsa", "id_ed25519", "credentials", "secrets.json",
    ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".envrc",
}


def _safe_member(name: str) -> PurePosixPath:
    if not name or "\\" in name or name.startswith("/"):
        raise ValueError("Archive contains an unsafe path.")
    path = PurePosixPath(name)
    if not path.parts or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Archive contains path traversal.")
    if path.parts and (path.parts[0].endswith(":") or ":" in path.parts[0]):
        raise ValueError("Archive contains a drive-qualified path.")
    lowered = [part.lower() for part in path.parts]
    if any(part in IGNORED_DIRS for part in lowered):
        raise ValueError("Archive contains a blocked directory.")
    filename = lowered[-1]
    if filename.startswith(".env") or filename in SECRET_NAMES:
        raise ValueError("Archive contains a sensitive file.")
    if filename.endswith((".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")):
        raise ValueError("Archive contains a sensitive key file.")
    return path


def extract_workspace_archive(data: bytes, destination: Path) -> tuple[int, int]:
    if not data or len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError("Archive is empty or exceeds the 50 MB compressed limit.")
    destination.mkdir(parents=True, exist_ok=False)
    count = total = 0
    seen: set[str] = set()
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            entry_count = 0
            for member in archive:
                entry_count += 1
                if entry_count > MAX_FILES:
                    raise ValueError("Archive contains too many entries.")
                if member.isdir():
                    # Directories are allowed only as safe path prefixes.
                    rel = _safe_member(member.name.rstrip("/"))
                    destination.joinpath(*rel.parts).mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile() or member.issym() or member.islnk():
                    raise ValueError("Archive contains a non-regular file.")
                rel = _safe_member(member.name)
                normalized = rel.as_posix()
                if normalized in seen:
                    raise ValueError("Archive contains duplicate paths.")
                seen.add(normalized)
                if member.size < 0 or member.size > MAX_EXPANDED_BYTES:
                    raise ValueError("Archive contains an oversized file.")
                total += member.size
                if total > MAX_EXPANDED_BYTES:
                    raise ValueError("Expanded archive exceeds 250 MB.")
                target = destination.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError("Archive entry could not be read.")
                written = 0
                with source, target.open("xb") as output:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > member.size or written > MAX_EXPANDED_BYTES:
                            raise ValueError("Archive entry exceeded its declared size.")
                        output.write(chunk)
                if written != member.size:
                    raise ValueError("Archive entry size mismatch.")
                count += 1
                if count > MAX_FILES:
                    raise ValueError("Archive contains too many files.")
        if count == 0:
            raise ValueError("Archive contains no project files.")
        return count, total
    except (tarfile.TarError, OSError):
        raise ValueError("Archive is invalid or could not be extracted.") from None
