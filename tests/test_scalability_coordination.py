from concurrent.futures import ThreadPoolExecutor
from threading import Event
import time

from app.scalability.coordination import distributed_conversation_lock


def test_same_conversation_lock_serializes_threads(monkeypatch):
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("SCALABILITY_REQUIRE_REDIS", raising=False)
    entered = Event()
    release = Event()
    order = []

    def first():
        with distributed_conversation_lock("user:project:session"):
            order.append("first-enter")
            entered.set()
            release.wait(timeout=3)
            order.append("first-exit")

    def second():
        entered.wait(timeout=3)
        with distributed_conversation_lock("user:project:session"):
            order.append("second-enter")

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(first)
        b = pool.submit(second)
        time.sleep(0.1)
        assert order == ["first-enter"]
        release.set()
        a.result(timeout=3)
        b.result(timeout=3)

    assert order == ["first-enter", "first-exit", "second-enter"]


def test_required_redis_fails_closed_when_url_missing(monkeypatch):
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setenv("SCALABILITY_REQUIRE_REDIS", "true")
    try:
        with distributed_conversation_lock("user:project:session"):
            assert False, "must not silently fall back to a process-local lock"
    except RuntimeError as exc:
        assert "REDIS_URL is required" in str(exc)
