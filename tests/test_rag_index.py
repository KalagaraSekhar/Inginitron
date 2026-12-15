
import json

from app import rag


def test_save_and_load_index_round_trip(tmp_path, monkeypatch):
    index_path = tmp_path / "rag_index.json"
    monkeypatch.setattr(rag, "INDEX_PATH", index_path)

    records = [
        {
            "file_path": "app/example.py",
            "start_line": 1,
            "end_line": 3,
            "text": "def example(): return True",
            "embedding": [0.1, 0.2, 0.3],
        }
    ]

    rag.save_index(records)

    assert index_path.exists()
    assert rag.load_index() == records


def test_load_index_returns_empty_list_when_missing(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        rag, "INDEX_PATH", tmp_path / "missing_index.json"
    )

    assert rag.load_index() == []


def test_load_index_rejects_invalid_json(tmp_path, monkeypatch):
    index_path = tmp_path / "rag_index.json"
    index_path.write_text("{invalid json", encoding="utf-8")
    monkeypatch.setattr(rag, "INDEX_PATH", index_path)

    try:
        rag.load_index()
        assert False, "Expected RuntimeError for invalid JSON"
    except RuntimeError as exc:
        assert "Could not load RAG index" in str(exc)


def test_load_index_rejects_non_list_json(tmp_path, monkeypatch):
    index_path = tmp_path / "rag_index.json"
    index_path.write_text(
        json.dumps({"records": []}),
        encoding="utf-8",
    )
    monkeypatch.setattr(rag, "INDEX_PATH", index_path)

    try:
        rag.load_index()
        assert False, "Expected RuntimeError for invalid index format"
    except RuntimeError as exc:
        assert "invalid format" in str(exc).lower()
