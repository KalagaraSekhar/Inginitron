from __future__ import annotations

from scripts import scalability_worker


class _FakeSession:
    def close(self):
        pass


def test_job_lease_loss_signals_agent_cancellation(monkeypatch):
    monkeypatch.setattr(scalability_worker, "HEARTBEAT_SECONDS", 0.01)
    monkeypatch.setattr(
        scalability_worker,
        "session_factory",
        lambda: (lambda: _FakeSession()),
    )
    monkeypatch.setattr(
        scalability_worker,
        "renew_job_lease",
        lambda *args, **kwargs: False,
    )

    heartbeat = scalability_worker.LeaseHeartbeat("job-123", "worker-123")

    with heartbeat:
        assert heartbeat.cancellation_event.wait(timeout=1)

    assert heartbeat.lease_lost.is_set()
    assert heartbeat.cancellation_event.is_set()
