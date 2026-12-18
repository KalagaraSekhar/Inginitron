"""Records what the agent loop actually did for one request.

The API returns this next to the reply, so clients can show which specialists
were consulted and which tools ran instead of guessing from the prompt.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Iterator


@dataclass
class AgentTrace:
    specialists: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)


_CURRENT: ContextVar[AgentTrace | None] = ContextVar("agent_trace", default=None)


@contextmanager
def record_agent_trace() -> Iterator[AgentTrace]:
    trace = AgentTrace()
    token = _CURRENT.set(trace)
    try:
        yield trace
    finally:
        _CURRENT.reset(token)


def trace_specialists(names: list[str]) -> None:
    if (trace := _CURRENT.get()) is not None:
        trace.specialists = list(names)


def trace_tool(name: str) -> None:
    if (trace := _CURRENT.get()) is not None:
        trace.tools.append(name)
