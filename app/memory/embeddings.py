"""Ollama-backed embeddings for persistent engineering memories."""
from __future__ import annotations
import math
from typing import Any
import ollama

EMBED_MODEL = "nomic-embed-text"
MAX_EMBED_INPUT_CHARS = 2000

def validate_embedding(values: Any) -> list[float]:
    if not isinstance(values, (list, tuple)) or not values:
        raise ValueError("Embedding is empty or malformed.")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Embedding contains a non-numeric value.")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Embedding contains a non-finite value.")
        result.append(number)
    if not any(result):
        raise ValueError("Embedding is a zero vector.")
    return result

def embed_memory_text(text: str) -> list[float]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Embedding input must be non-empty.")
    if len(text) > MAX_EMBED_INPUT_CHARS:
        raise ValueError("Embedding input exceeds the configured limit.")
    response = ollama.embed(model=EMBED_MODEL, input=text.strip())
    embeddings = response.get("embeddings", [])
    if not embeddings:
        raise RuntimeError("Ollama returned no embedding.")
    return validate_embedding(embeddings[0])

def cosine_similarity(first: list[float], second: list[float]) -> float:
    first, second = validate_embedding(first), validate_embedding(second)
    if len(first) != len(second):
        raise ValueError("Embedding dimensions do not match.")
    dot = sum(a*b for a, b in zip(first, second))
    na = math.sqrt(sum(x*x for x in first))
    nb = math.sqrt(sum(x*x for x in second))
    return dot / (na * nb)
