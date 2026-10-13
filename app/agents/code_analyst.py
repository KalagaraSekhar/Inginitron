
"""DevPilot specialist for source-code analysis."""

from .base import AgentResult, BaseAgent


class CodeAnalystAgent(BaseAgent):
    """Handles requests to understand or inspect source code."""

    name = "code_analyst"

    KEYWORDS = (
        "explain code",
        "understand code",
        "analyze code",
        "analyse code",
        "code structure",
        "how does",
        "where is",
        "find the function",
        "inspect code",
    )

    def can_handle(self, task: str) -> bool:
        """Check whether the request is about code analysis."""
        normalized = task.casefold()
        return any(keyword in normalized for keyword in self.KEYWORDS)

    def run(self, task: str) -> AgentResult:
        """Return a task description for the orchestrator to execute.

        This agent does not call an LLM or execute tools itself.
        The orchestrator will use the task and existing DevPilot
        tools to gather evidence.
        """
        if not task or not task.strip():
            return AgentResult(
                agent_name=self.name,
                task=task,
                success=False,
                output="No code-analysis task was provided.",
            )

        return AgentResult(
            agent_name=self.name,
            task=task,
            success=True,
            output=(
                "Code-analysis task accepted. Inspect relevant "
                "project files and search results before explaining "
                "the code. Do not invent source code or findings."
            ),
        )
