
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AgentResult:
    """Standard result returned by a specialist agent."""

    agent_name: str
    task: str
    success: bool
    output: str


class BaseAgent(ABC):
    """Common interface for DevPilot specialist agents."""

    name = "base"

    @abstractmethod
    def can_handle(self, task: str) -> bool:
        """Return whether this agent can handle the task."""
        raise NotImplementedError

    @abstractmethod
    def run(self, task: str) -> AgentResult:
        """Execute the task and return a standard result."""
        raise NotImplementedError
