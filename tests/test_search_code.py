
from app import devpilot


def test_search_code_excludes_backup_files(tmp_path, monkeypatch):
    # Create one real source file and three backup files.
    (tmp_path / "auth.py").write_text(
        "UNIQUE_AUTH_MARKER\n",
        encoding="utf-8",
    )
    (tmp_path / "auth.py.devpilot.bak").write_text(
        "UNIQUE_AUTH_MARKER\n",
        encoding="utf-8",
    )
    (tmp_path / "old.bak").write_text(
        "UNIQUE_AUTH_MARKER\n",
        encoding="utf-8",
    )
    (tmp_path / "editor.py~").write_text(
        "UNIQUE_AUTH_MARKER\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(devpilot, "PROJECT_ROOT", tmp_path)

    results = devpilot.search_code("UNIQUE_AUTH_MARKER")

    assert "auth.py:1:" in results
    assert "auth.py.devpilot.bak" not in results
    assert "old.bak" not in results
    assert "editor.py~" not in results


def test_read_file_rejects_backup_files(tmp_path, monkeypatch):
    backup = tmp_path / "auth.py.devpilot.bak"
    backup.write_text(
        "OUTDATED_AUTH_CODE\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(devpilot, "PROJECT_ROOT", tmp_path)

    result = devpilot.read_file("auth.py.devpilot.bak")

    assert result == (
        "Backup files are excluded from source inspection."
    )
    assert "OUTDATED_AUTH_CODE" not in result


def test_search_code_excludes_rag_metadata(tmp_path, monkeypatch):
    metadata_dir = tmp_path / ".devpilot"
    metadata_dir.mkdir()

    (metadata_dir / "rag_freshness_metadata.json").write_text(
        '{"tests/test_search_code.py": "UNIQUE_RAG_MARKER"}',
        encoding="utf-8",
    )
    (tmp_path / "auth.py").write_text(
        "UNIQUE_RAG_MARKER\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(devpilot, "PROJECT_ROOT", tmp_path)

    results = devpilot.search_code("UNIQUE_RAG_MARKER")

    assert "auth.py:1:" in results
    assert "rag_freshness_metadata.json" not in results
