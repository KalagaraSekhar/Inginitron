from __future__ import annotations

from datetime import timedelta
import sys
import types

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.auth.models import User  # noqa: F401 - register FK target metadata
from app.projects.models import Project  # noqa: F401 - register FK target metadata
from app.scalability.jobs import (
    AgentJob,
    claim_next_job,
    complete_job,
    complete_job_with_chat_turn,
    enqueue_agent_chat,
    fail_job,
    renew_job_lease,
    utc_now,
)


@pytest.fixture
def job_session():
    engine = create_engine("sqlite://")
    # Only the job table is created; imported User/Project models register its
    # FK targets. SQLite FK enforcement is intentionally not enabled here.
    AgentJob.__table__.create(engine)
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE test_chat_effects (id INTEGER PRIMARY KEY, marker TEXT NOT NULL)"
        ))
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _utc(value):
    return value.replace(tzinfo=utc_now().tzinfo) if value.tzinfo is None else value


def _queued_job(db, *, attempts=0, max_attempts=3, idempotency_key=None):
    job = AgentJob(
        user_id="user-1",
        project_id="project-1",
        job_type="agent_chat",
        status="queued",
        payload='{"message":"hello","session_id":"session-1"}',
        attempts=attempts,
        max_attempts=max_attempts,
        available_at=utc_now() - timedelta(seconds=1),
        created_at=utc_now(),
        idempotency_key=idempotency_key,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_claim_sets_worker_lease_and_heartbeat(job_session):
    job = _queued_job(job_session)

    claimed = claim_next_job(job_session, "worker-a", lease_seconds=30)

    assert claimed is not None
    assert claimed.id == job.id
    assert claimed.status == "running"
    assert claimed.worker_id == "worker-a"
    assert claimed.attempts == 1
    assert claimed.lease_expires_at is not None
    assert claimed.heartbeat_at is not None


def test_heartbeat_renews_only_current_unexpired_owner(job_session):
    job = _queued_job(job_session)
    claimed = claim_next_job(job_session, "worker-a", lease_seconds=30)
    original_expiry = claimed.lease_expires_at

    assert renew_job_lease(job_session, job.id, "worker-a", lease_seconds=60)
    job_session.refresh(claimed)
    assert claimed.lease_expires_at > original_expiry
    assert not renew_job_lease(job_session, job.id, "worker-b", lease_seconds=60)


def test_expired_lease_is_reclaimed_with_backoff(job_session, monkeypatch):
    monkeypatch.setenv("JOB_RETRY_BASE_SECONDS", "2")
    job = _queued_job(job_session)
    claimed = claim_next_job(job_session, "worker-a", lease_seconds=30)
    claimed.lease_expires_at = utc_now() - timedelta(seconds=1)
    job_session.commit()

    assert claim_next_job(job_session, "worker-b", lease_seconds=30) is None
    job_session.refresh(claimed)
    assert claimed.status == "queued"
    assert claimed.worker_id is None
    assert _utc(claimed.available_at) > utc_now()

    claimed.available_at = utc_now() - timedelta(seconds=1)
    job_session.commit()
    reclaimed = claim_next_job(job_session, "worker-b", lease_seconds=30)
    assert reclaimed is not None
    assert reclaimed.id == job.id
    assert reclaimed.worker_id == "worker-b"
    assert reclaimed.attempts == 2


def test_expired_lease_at_attempt_limit_fails_job(job_session):
    job = _queued_job(job_session, attempts=1, max_attempts=1)
    job.status = "running"
    job.worker_id = "worker-a"
    job.attempts = 1
    job.lease_expires_at = utc_now() - timedelta(seconds=1)
    job_session.commit()

    assert claim_next_job(job_session, "worker-b", lease_seconds=30) is None
    job_session.refresh(job)
    assert job.status == "failed"
    assert job.error_code == "worker_lease_expired"
    assert job.finished_at is not None


def test_fail_job_uses_exponential_backoff_and_rejects_stale_owner(job_session, monkeypatch):
    monkeypatch.setenv("JOB_RETRY_BASE_SECONDS", "2")
    monkeypatch.setenv("JOB_RETRY_MAX_SECONDS", "20")
    job = _queued_job(job_session)
    claim_next_job(job_session, "worker-a", lease_seconds=30)

    assert not fail_job(job_session, job.id, "worker-b", "temporary_error")
    assert fail_job(job_session, job.id, "worker-a", "temporary_error")
    job_session.refresh(job)
    assert job.status == "queued"
    assert _utc(job.available_at) >= utc_now() + timedelta(seconds=1)


def test_idempotency_key_returns_existing_job_and_rejects_changed_payload(job_session):
    first = enqueue_agent_chat(
        job_session, "user-1", "project-1", "hello", "session-1", "request-123"
    )
    duplicate = enqueue_agent_chat(
        job_session, "user-1", "project-1", "hello", "session-1", "request-123"
    )

    assert duplicate.id == first.id
    with pytest.raises(ValueError, match="different request"):
        enqueue_agent_chat(
            job_session, "user-1", "project-1", "different", "session-1", "request-123"
        )


def test_completion_and_chat_persistence_share_one_transaction(job_session, monkeypatch):
    fake_conversations = types.ModuleType("app.conversations")

    def persist_stub(db, *args, **kwargs):
        db.execute(text("INSERT INTO test_chat_effects (marker) VALUES ('persisted')"))

    fake_conversations.persist_chat_turn = persist_stub
    monkeypatch.setitem(sys.modules, "app.conversations", fake_conversations)

    job = _queued_job(job_session)
    claim_next_job(job_session, "worker-a", lease_seconds=30)

    assert complete_job_with_chat_turn(
        job_session,
        job.id,
        "worker-a",
        '{"reply":"done"}',
        user_id="user-1",
        project_id="project-1",
        session_id="session-1",
        user_message="hello",
        assistant_reply="done",
    )
    job_session.refresh(job)
    assert job.status == "succeeded"
    assert job_session.scalar(text("SELECT COUNT(*) FROM test_chat_effects")) == 1


def test_failed_chat_persistence_rolls_back_job_completion(job_session, monkeypatch):
    fake_conversations = types.ModuleType("app.conversations")

    def persist_then_fail(db, *args, **kwargs):
        db.execute(text("INSERT INTO test_chat_effects (marker) VALUES ('must-rollback')"))
        raise RuntimeError("simulated persistence failure")

    fake_conversations.persist_chat_turn = persist_then_fail
    monkeypatch.setitem(sys.modules, "app.conversations", fake_conversations)

    job = _queued_job(job_session)
    claim_next_job(job_session, "worker-a", lease_seconds=30)

    with pytest.raises(RuntimeError, match="simulated persistence failure"):
        complete_job_with_chat_turn(
            job_session,
            job.id,
            "worker-a",
            '{"reply":"done"}',
            user_id="user-1",
            project_id="project-1",
            session_id="session-1",
            user_message="hello",
            assistant_reply="done",
        )

    job_session.refresh(job)
    assert job.status == "running"
    assert job_session.scalar(text("SELECT COUNT(*) FROM test_chat_effects")) == 0


def test_expired_or_wrong_owner_cannot_complete_job(job_session):
    job = _queued_job(job_session)
    claim_next_job(job_session, "worker-a", lease_seconds=30)

    assert not complete_job(job_session, job.id, "worker-b", '{"reply":"wrong"}')
    job.lease_expires_at = utc_now() - timedelta(seconds=1)
    job_session.commit()
    assert not complete_job(job_session, job.id, "worker-a", '{"reply":"late"}')
    job_session.refresh(job)
    assert job.status == "running"


def test_redis_conversation_lock_renews_and_releases_owner_token(monkeypatch):
    from app.scalability.coordination import distributed_conversation_lock

    class FakeLockError(Exception):
        pass

    class FakeLock:
        def __init__(self):
            self.extend_calls = 0
            self.released = False

        def acquire(self, blocking=True):
            return True

        def extend(self, seconds, replace_ttl=False):
            self.extend_calls += 1
            assert replace_ttl is True
            return True

        def release(self):
            self.released = True

    class FakeClient:
        def __init__(self):
            self.lock_instance = FakeLock()
            self.closed = False

        def lock(self, *args, **kwargs):
            assert kwargs["thread_local"] is False
            return self.lock_instance

        def close(self):
            self.closed = True

    client = FakeClient()
    fake_redis = types.ModuleType("redis")
    fake_redis.Redis = types.SimpleNamespace(from_url=lambda *args, **kwargs: client)
    fake_redis.exceptions = types.SimpleNamespace(LockError=FakeLockError)
    monkeypatch.setitem(sys.modules, "redis", fake_redis)
    monkeypatch.setenv("REDIS_URL", "redis://test")
    monkeypatch.setenv("SCALABILITY_REQUIRE_REDIS", "true")

    with distributed_conversation_lock("user:project:session", timeout_seconds=3):
        import time
        time.sleep(1.1)

    assert client.lock_instance.extend_calls >= 1
    assert client.lock_instance.released is True
    assert client.closed is True


def test_redis_lock_loss_is_reported_and_not_released_as_owner(monkeypatch):
    from app.scalability.coordination import distributed_conversation_lock

    class FakeLockError(Exception):
        pass

    class FakeLock:
        def acquire(self, blocking=True):
            return True

        def extend(self, seconds, replace_ttl=False):
            return False

        def release(self):
            raise FakeLockError("token no longer owns lock")

    class FakeClient:
        def lock(self, *args, **kwargs):
            return FakeLock()

        def close(self):
            pass

    fake_redis = types.ModuleType("redis")
    fake_redis.Redis = types.SimpleNamespace(from_url=lambda *args, **kwargs: FakeClient())
    fake_redis.exceptions = types.SimpleNamespace(LockError=FakeLockError)
    monkeypatch.setitem(sys.modules, "redis", fake_redis)
    monkeypatch.setenv("REDIS_URL", "redis://test")
    monkeypatch.setenv("SCALABILITY_REQUIRE_REDIS", "true")

    from app.scalability.coordination import distributed_conversation_lock
    with pytest.raises(RuntimeError, match="lock lease was lost"):
        with distributed_conversation_lock("user:project:session", timeout_seconds=3):
            import time
            time.sleep(1.1)


def test_retry_delay_is_exponential_and_capped(monkeypatch):
    from app.scalability.jobs import retry_delay_seconds

    monkeypatch.setenv("JOB_RETRY_BASE_SECONDS", "3")
    monkeypatch.setenv("JOB_RETRY_MAX_SECONDS", "10")
    assert retry_delay_seconds(1) == 3
    assert retry_delay_seconds(2) == 6
    assert retry_delay_seconds(3) == 10
    assert retry_delay_seconds(8) == 10
