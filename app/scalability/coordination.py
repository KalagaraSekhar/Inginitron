from __future__ import annotations

from contextlib import contextmanager
from threading import Event, Lock, Thread
import hashlib
import os
from typing import Iterator

_LOCAL_LOCKS: dict[str, Lock] = {}
_LOCAL_LOCKS_GUARD = Lock()


def _local_lock(key: str) -> Lock:
    with _LOCAL_LOCKS_GUARD:
        return _LOCAL_LOCKS.setdefault(key, Lock())


@contextmanager
def distributed_conversation_lock(key: str, timeout_seconds: int = 3600) -> Iterator[None]:
    """Serialize conversation turns and renew Redis leases while held.

    The process-local fallback is only suitable for single-process development.
    Redis locks are extended by a heartbeat thread and released only by their owner.
    """
    if timeout_seconds < 3:
        raise ValueError("timeout_seconds must be at least 3.")

    redis_url = os.getenv("REDIS_URL", "").strip()
    require_redis = os.getenv("SCALABILITY_REQUIRE_REDIS", "false").lower() == "true"
    if not redis_url:
        if require_redis:
            raise RuntimeError("REDIS_URL is required when SCALABILITY_REQUIRE_REDIS=true.")
        lock = _local_lock(key)
        acquired = lock.acquire(timeout=timeout_seconds)
        if not acquired:
            raise TimeoutError("Conversation is busy; retry shortly.")
        try:
            yield
        finally:
            lock.release()
        return

    try:
        import redis
    except ImportError as exc:
        if require_redis:
            raise RuntimeError("Redis package is required for distributed coordination.") from exc
        lock = _local_lock(key)
        acquired = lock.acquire(timeout=timeout_seconds)
        if not acquired:
            raise TimeoutError("Conversation is busy; retry shortly.")
        try:
            yield
        finally:
            lock.release()
        return

    client = redis.Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=5,
    )
    lock_name = "inginitron:conversation:" + hashlib.sha256(key.encode("utf-8")).hexdigest()
    # thread_local=False lets the renewal thread and owner thread share the token.
    lock = client.lock(
        lock_name,
        timeout=timeout_seconds,
        blocking_timeout=timeout_seconds,
        thread_local=False,
    )
    acquired = False
    stop = Event()
    lease_lost = Event()
    heartbeat_interval = max(0.5, min(timeout_seconds / 3, 30.0))

    def renew() -> None:
        while not stop.wait(heartbeat_interval):
            try:
                if not lock.extend(timeout_seconds, replace_ttl=True):
                    lease_lost.set()
                    return
            except Exception:
                lease_lost.set()
                return

    heartbeat: Thread | None = None
    try:
        acquired = lock.acquire(blocking=True)
        if not acquired:
            raise TimeoutError("Conversation is busy; retry shortly.")
        heartbeat = Thread(target=renew, name="conversation-lock-heartbeat", daemon=True)
        heartbeat.start()
        yield
        if lease_lost.is_set():
            raise RuntimeError("Conversation lock lease was lost; refusing to persist this turn.")
    finally:
        stop.set()
        if heartbeat is not None:
            heartbeat.join(timeout=5)
        if acquired:
            try:
                lock.release()
            except redis.exceptions.LockError:
                if not lease_lost.is_set():
                    raise
        client.close()
