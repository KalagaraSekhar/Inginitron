import io
import tarfile

import pytest

from sandbox_host.archive import extract_workspace_archive


def _archive(name, content=b"ok", kind="file"):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        info = tarfile.TarInfo(name)
        if kind == "symlink":
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            archive.addfile(info)
        else:
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return stream.getvalue()


def test_extracts_regular_project_file(tmp_path):
    destination = tmp_path / "workspace"
    count, total = extract_workspace_archive(_archive("src/main.py", b"print(1)"), destination)
    assert (count, total) == (1, 8)
    assert (destination / "src/main.py").read_text() == "print(1)"


@pytest.mark.parametrize("name", ["../escape.txt", "/etc/passwd", "C:/Windows/x", ".", ".env", "keys/private.pem"])
def test_rejects_unsafe_or_secret_archive_paths(tmp_path, name):
    with pytest.raises(ValueError):
        extract_workspace_archive(_archive(name), tmp_path / "workspace")


def test_rejects_symlinks(tmp_path):
    with pytest.raises(ValueError, match="non-regular"):
        extract_workspace_archive(_archive("link", kind="symlink"), tmp_path / "workspace")


def test_archive_entry_count_is_limited_before_full_materialization(tmp_path):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        for index in range(5001):
            payload = b"x"
            info = tarfile.TarInfo(f"f{index}.txt")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
    with pytest.raises(ValueError, match="too many entries"):
        extract_workspace_archive(stream.getvalue(), tmp_path / "workspace")
