
"""DevPilot specialist for repository research using local RAG."""

from .base import AgentResult, BaseAgent


class ResearchAgent(BaseAgent):
    """Recognizes tasks that require repository knowledge retrieval."""

    name = "research_agent"

    KEYWORDS = (
        "search the repository",
        "search the codebase",
        "find documentation",
        "research the project",
        "according to the code",
        "according to the repository",
        "what does the project say",
        "project documentation",
        "where is this documented",
        "find relevant context",
        "find in the codebase",
        "find in the repository",
        "search for",
        "locate the function",
        "locate the class",
        "in the codebase",
    )

    def can_handle(self, task: str) -> bool:
        """Return whether the request appears to need repository research."""
        normalized = task.casefold()
        return any(keyword in normalized for keyword in self.KEYWORDS)

    def run(self, task: str) -> AgentResult:
        """Prepare a research task for the orchestrator."""
        if not task or not task.strip():
            return AgentResult(
                agent_name=self.name,
                task=task,
                success=False,
                output="No research task was provided.",
            )

        return AgentResult(
            agent_name=self.name,
            task=task,
            success=True,
            output=(
                "Research task accepted. Retrieve relevant repository "
                "context using local RAG, verify important claims against "
                "source evidence, and identify any gaps in the available "
                "information."
            ),
        )
