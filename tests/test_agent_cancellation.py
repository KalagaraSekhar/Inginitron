from __future__ import annotations

from threading import Event

import pytest

from app.agent_cancellation import AgentExecutionCancelled, check_agent_cancellation


def test_agent_cancellation_is_raised_at_safe_boundary():
    cancellation = Event()
    cancellation.set()

    with pytest.raises(AgentExecutionCancelled, match="agent_execution_cancelled"):
        check_agent_cancellation(cancellation)


def test_agent_without_cancellation_event_remains_compatible():
    check_agent_cancellation(None)
