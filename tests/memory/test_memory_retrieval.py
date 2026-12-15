from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from app.memory import retrieval

def test_keyword_score_rewards_exact_identifiers():
    assert retrieval._keyword_score("JWT refresh_token", "refresh_token rotated after JWT validation", "configuration") > .5

def test_recency_score_is_bounded():
    now = datetime.now(timezone.utc)
    assert retrieval._recency_score(now, now) == 1.0
    assert 0 < retrieval._recency_score(now, now) <= 1.0

@pytest.mark.parametrize("top_k", [0, -1, 21, True, 1.5])
def test_rejects_invalid_top_k(top_k):
    with pytest.raises(ValueError):
        retrieval.retrieve_memories(SimpleNamespace(), user_id="u1", query="architecture", top_k=top_k)

def test_rejects_empty_query():
    with pytest.raises(ValueError):
        retrieval.retrieve_memories(SimpleNamespace(), user_id="u1", query=" ")

def test_rejects_missing_user():
    with pytest.raises(ValueError):
        retrieval.retrieve_memories(SimpleNamespace(), user_id="", query="architecture")
