
import json

from app import rag


def test_freshness_detects_added_file(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        rag, "FRESHNESS_METADATA_PATH",
        tmp_path / ".devpilot" / "rag_freshness_metadata.json",
    )
    monkeypatch.setattr(rag, "ALLOWED_EXTENSIONS", {".py"})
    monkeypatch.setattr(rag, "IGNORED_DIRECTORIES", {".devpilot"})

    (tmp_path / "existing.py").write_text("print('old')")

    rag.save_freshness_metadata()

    (tmp_path / "new.py").write_text("print('new')")

    result = rag.check_index_freshness()

    assert result["added"] == ["new.py"]
    assert result["modified"] == []
    assert result["deleted"] == []


def test_freshness_detects_deleted_file(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        rag, "FRESHNESS_METADATA_PATH",
        tmp_path / ".devpilot" / "rag_freshness_metadata.json",
    )
    monkeypatch.setattr(rag, "ALLOWED_EXTENSIONS", {".py"})
    monkeypatch.setattr(rag, "IGNORED_DIRECTORIES", {".devpilot"})

    old_file = tmp_path / "old.py"
    old_file.write_text("print('old')")

    rag.save_freshness_metadata()
    old_file.unlink()

    result = rag.check_index_freshness()

    assert result["deleted"] == ["old.py"]


def test_freshness_detects_modified_file(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        rag, "FRESHNESS_METADATA_PATH",
        tmp_path / ".devpilot" / "rag_freshness_metadata.json",
    )
    monkeypatch.setattr(rag, "ALLOWED_EXTENSIONS", {".py"})
    monkeypatch.setattr(rag, "IGNORED_DIRECTORIES", {".devpilot"})

    source = tmp_path / "app.py"
    source.write_text("x = 1")

    rag.save_freshness_metadata()

    source.write_text("x = 1000")

    result = rag.check_index_freshness()

    assert result["modified"] == ["app.py"]


def test_freshness_detects_same_size_content_change(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        rag,
        "FRESHNESS_METADATA_PATH",
        tmp_path / ".devpilot" / "rag_freshness_metadata.json",
    )
    monkeypatch.setattr(rag, "ALLOWED_EXTENSIONS", {".py"})
    monkeypatch.setattr(rag, "IGNORED_DIRECTORIES", {".devpilot"})

    source = tmp_path / "app.py"
    source.write_text("x = 1", encoding="utf-8")

    rag.save_freshness_metadata()

    original_stat = source.stat()
    source.write_text("x = 2", encoding="utf-8")

    # Preserve the original modification time.
    import os
    os.utime(
        source,
        ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns),
    )

    result = rag.check_index_freshness()

    assert result["modified"] == ["app.py"]


def test_freshness_reports_missing_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        rag,
        "FRESHNESS_METADATA_PATH",
        tmp_path / ".devpilot" / "rag_freshness_metadata.json",
    )

    result = rag.check_index_freshness()

    assert result["status"]
    assert result["added"] == []
    assert result["modified"] == []
    assert result["deleted"] == []


def test_retrieve_context_warns_when_index_is_stale(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(rag, "INDEX_PATH", tmp_path / "rag_index.json")
    monkeypatch.setattr(
        rag,
        "INDEX_METADATA_PATH",
        tmp_path / "rag_index_metadata.json",
    )
    monkeypatch.setattr(
        rag,
        "FRESHNESS_METADATA_PATH",
        tmp_path / "rag_freshness_metadata.json",
    )

    # A minimal existing index record.
    rag.save_index([
        {
            "file_path": "app.py",
            "start_line": 1,
            "end_line": 1,
            "text": "x = 1",
            "embedding": [1.0, 0.0],
        }
    ])

    # Simulate stale-index detection.
    monkeypatch.setattr(
        rag,
        "check_index_freshness",
        lambda: {
            "added": [],
            "modified": ["app.py"],
            "deleted": [],
            "status": [],
        },
    )

    result = rag.retrieve_context("Explain app.py")

    assert "RAG index is stale" in result
    assert "app.py" in result
