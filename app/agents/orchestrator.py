
"""Coordinate DevPilot's specialist agents."""

from .base import AgentResult, BaseAgent
from .code_analyst import CodeAnalystAgent
from .debug_agent import DebugAgent
from .research_agent import ResearchAgent
from .review_agent import ReviewAgent


class Orchestrator:
    """Route tasks to a suitable specialist agent."""

    def __init__(self, agents: list[BaseAgent] | None = None):
        self.agents = agents if agents is not None else [
        DebugAgent(),
        ReviewAgent(),
        ResearchAgent(),
        CodeAnalystAgent(),
        ]

    def select_agent(self, task: str) -> BaseAgent | None:
        """Select the first specialist that recognizes the task."""
        if not task or not task.strip():
            return None

        for agent in self.agents:
            if agent.can_handle(task):
                return agent

        return None

    def run(self, task: str) -> AgentResult:
        """Execute a task through the selected specialist."""
        agent = self.select_agent(task)

        if agent is None:
            return AgentResult(
                agent_name="orchestrator",
                task=task,
                success=False,
                output=(
                    "No specialist matched this task. "
                    "Try describing whether you want code analysis, "
                    "debugging, repository research, or a review."
                ),
            )

        try:
            result = agent.run(task)
        except Exception as error:
            return AgentResult(
                agent_name=agent.name,
                task=task,
                success=False,
                output=f"Specialist agent failed: {error}",
            )

        return result


    def get_guidance(self, task: str) -> AgentResult:
        """Return specialist guidance or a transparent safe fallback."""
        result = self.run(task)

        if result.success:
            return result

        return AgentResult(
            agent_name="general",
            task=task,
            success=True,
            output=(
                "A specialist could not handle this request. "
                f"Reason: {result.output}\n"
                "Continue using the existing DevPilot tools. "
                "Gather evidence before making claims, distinguish "
                "verified facts from assumptions, and preserve all "
                "existing safety requirements."
            ),
        )