
import json

import pytest

from app import rag


def test_save_index_metadata_records_model_and_dimensions(tmp_path, monkeypatch):
    metadata_path = tmp_path / "rag_index_metadata.json"

    monkeypatch.setattr(rag, "INDEX_METADATA_PATH", metadata_path)

    rag.save_index_metadata(768)

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    assert metadata["embedding_model"] == rag.EMBED_MODEL
    assert metadata["embedding_dimensions"] == 768


def test_save_index_metadata_supports_dynamic_dimensions(
    tmp_path, monkeypatch
):
    metadata_path = tmp_path / "rag_index_metadata.json"

    monkeypatch.setattr(
        rag, "INDEX_METADATA_PATH", metadata_path
    )

    rag.save_index_metadata(1024)

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    assert metadata["embedding_model"] == rag.EMBED_MODEL
    assert metadata["embedding_dimensions"] == 1024



def test_validate_index_metadata_accepts_matching_model(tmp_path, monkeypatch):
    metadata_path = tmp_path / "rag_index_metadata.json"
    metadata_path.write_text(
        json.dumps({
            "embedding_model": rag.EMBED_MODEL,
            "embedding_dimensions": 768,
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(rag, "INDEX_METADATA_PATH", metadata_path)

    rag.validate_index_metadata()


def test_validate_index_metadata_rejects_mismatched_model(tmp_path, monkeypatch):
    metadata_path = tmp_path / "rag_index_metadata.json"
    metadata_path.write_text(
        json.dumps({
            "embedding_model": "different-embedding-model",
            "embedding_dimensions": 768,
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(rag, "INDEX_METADATA_PATH", metadata_path)

    with pytest.raises(RuntimeError, match="embedding model mismatch"):
        rag.validate_index_metadata()


def test_validate_index_metadata_allows_legacy_index(tmp_path, monkeypatch):
    metadata_path = tmp_path / "rag_index_metadata.json"

    monkeypatch.setattr(rag, "INDEX_METADATA_PATH", metadata_path)

    # No metadata file: existing legacy indexes remain supported.
    rag.validate_index_metadata()


def test_validate_index_metadata_returns_saved_dimensions(
    tmp_path, monkeypatch
):
    metadata_path = tmp_path / "rag_index_metadata.json"

    metadata_path.write_text(
        json.dumps({
            "embedding_model": rag.EMBED_MODEL,
            "embedding_dimensions": 1024,
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        rag, "INDEX_METADATA_PATH", metadata_path
    )

    assert rag.validate_index_metadata() == 1024
