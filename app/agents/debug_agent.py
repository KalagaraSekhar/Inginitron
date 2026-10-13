
"""DevPilot specialist for debugging software problems."""

from .base import AgentResult, BaseAgent


class DebugAgent(BaseAgent):
    """Recognizes and prepares software-debugging tasks."""

    name = "debug_agent"

    KEYWORDS = (
        "debug",
        "bug",
        "error",
        "exception",
        "traceback",
        "crash",
        "failing test",
        "test failure",
        "not working",
        "doesn't work",
        "does not work",
    )

    def can_handle(self, task: str) -> bool:
        """Return whether the request appears to involve debugging."""
        normalized = task.casefold()
        return any(keyword in normalized for keyword in self.KEYWORDS)

    def run(self, task: str) -> AgentResult:
        """Prepare a debugging task for the orchestrator."""
        if not task or not task.strip():
            return AgentResult(
                agent_name=self.name,
                task=task,
                success=False,
                output="No debugging task was provided.",
            )

        return AgentResult(
            agent_name=self.name,
            task=task,
            success=True,
            output=(
                "Debugging task accepted. Inspect relevant source "
                "files, reproduce the problem when practical, and "
                "use test results as evidence. Distinguish confirmed "
                "causes from hypotheses. Do not modify files without "
                "explicit human approval."
            ),
        )
