from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from app import rag


def test_chunk_text_has_one_based_lines_and_overlap(monkeypatch):
    monkeypatch.setattr(rag, "CHUNK_LINES", 4)
    monkeypatch.setattr(rag, "CHUNK_OVERLAP", 1)

    chunks = rag.chunk_text("a\nb\nc\nd\ne\nf")

    assert chunks[0]["start_line"] == 1
    assert chunks[0]["end_line"] == 4
    assert chunks[1]["start_line"] == 4
    assert chunks[1]["end_line"] == 6


def test_chunk_text_empty_input():
    assert rag.chunk_text("") == []
    assert rag.chunk_text(" \n ") == []


def test_cosine_similarity():
    assert rag.cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert rag.cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_similarity_rejects_dimension_mismatch():
    with pytest.raises(ValueError):
        rag.cosine_similarity([1.0], [1.0, 2.0])


def test_validate_vector_rejects_nan():
    with pytest.raises(RuntimeError):
        rag._validate_vector([float("nan")])


def test_keyword_score_prefers_exact_identifier():
    query = "generate_final_answer"
    exact = {
        "file_path": "app/devpilot.py",
        "text": "def generate_final_answer(reason):\n    return reason",
    }
    unrelated = {
        "file_path": "app/other.py",
        "text": "def create_answer():\n    pass",
    }

    terms = rag._query_terms(query)
    assert rag._keyword_score(query, exact, terms) > rag._keyword_score(
        query, unrelated, terms
    )


def test_validate_record_checks_metadata():
    valid = {
        "file_path": "app/main.py",
        "start_line": 1,
        "end_line": 2,
        "text": "print('hi')",
        "embedding": [0.1, 0.2],
    }
    assert rag._validate_record(valid, 2)
    assert not rag._validate_record({**valid, "start_line": 0}, 2)
    assert not rag._validate_record({**valid, "embedding": [0.1]}, 2)


def test_freshness_error_for_missing_metadata():
    message = rag._freshness_error({
        "added": [], "modified": [], "deleted": [],
        "status": ["metadata missing"],
    })
    assert "cannot be verified" in message


def test_freshness_error_for_changed_files():
    message = rag._freshness_error({
        "added": ["new.py"],
        "modified": ["changed.py"],
        "deleted": ["gone.py"],
        "status": [],
    })
    assert "stale" in message.lower()
    assert "new.py" in message
    assert "changed.py" in message
    assert "gone.py" in message


def test_recall_precision_and_mrr_metrics():
    retrieved = ["a.py", "b.py", "c.py"]
    relevant = {"b.py", "c.py"}

    assert rag.recall_at_k(retrieved, relevant, 2) == pytest.approx(0.5)
    assert rag.precision_at_k(retrieved, relevant, 2) == pytest.approx(0.5)
    assert rag.reciprocal_rank(retrieved, relevant) == pytest.approx(0.5)
    assert rag.ndcg_at_k(retrieved, relevant, 3) > 0


def test_extract_explicit_function_reference():
    assert rag._extract_explicit_symbol("Explain generate_final_answer()") == (
        "function", "generate_final_answer"
    )


def test_extract_explicit_class_reference():
    assert rag._extract_explicit_symbol("Explain class BaseAgent") == (
        "class", "BaseAgent"
    )


def test_extract_explicit_method_reference():
    assert rag._extract_explicit_symbol("Explain method BaseAgent.run") == (
        "method", "BaseAgent.run"
    )


def test_ask_project_returns_evidence_without_calling_llm(monkeypatch):
    monkeypatch.setattr(
        rag,
        "find_python_function",
        lambda name: (
            "Source: app/sample.py\nFunction: example\n"
            "Current source lines: 1-2\n```python\n"
            "def example():\n    return 1\n```"
        ),
    )

    def fail_if_called(*args, **kwargs):
        raise AssertionError("ask_project must not call an LLM directly")

    monkeypatch.setattr(rag.ollama, "chat", fail_if_called)

    result = rag.ask_project("Explain example()")

    assert "REPOSITORY EVIDENCE" in result
    assert "app/sample.py" in result
    assert "Current source lines: 1-2" in result


def test_ask_project_returns_retrieval_error(monkeypatch):
    monkeypatch.setattr(
        rag, "retrieve_context",
        lambda question: "The RAG index is stale. Re-index first.",
    )
    result = rag.ask_project("How does authentication work?")
    assert "stale" in result.lower()


def test_resolve_project_file_rejects_traversal():
    with pytest.raises(ValueError):
        rag._resolve_project_file("../outside.py")


def test_index_metadata_round_trip(tmp_path, monkeypatch):
    metadata_path = tmp_path / "rag_index_metadata.json"
    monkeypatch.setattr(rag, "INDEX_METADATA_PATH", metadata_path)

    rag.save_index_metadata(768)

    assert rag.validate_index_metadata() == 768
    data = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert data["embedding_model"] == rag.EMBED_MODEL


def test_natural_language_word_is_not_mistaken_for_function_name():
    assert rag._extract_explicit_symbol("How does authentication work?") is None


def test_explicit_function_phrase_is_still_detected():
    assert rag._extract_explicit_symbol("Explain function authentication") == (
        "function", "authentication"
    )
