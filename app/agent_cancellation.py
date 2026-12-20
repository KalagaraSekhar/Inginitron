from __future__ import annotations

from threading import Event


class AgentExecutionCancelled(RuntimeError):
    """Raised when an agent should stop at its next safe execution boundary."""


def check_agent_cancellation(cancellation_event: Event | None) -> None:
    """Raise when cooperative cancellation has been requested."""
    if cancellation_event is not None and cancellation_event.is_set():
        raise AgentExecutionCancelled("agent_execution_cancelled")
