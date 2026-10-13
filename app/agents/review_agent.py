
"""DevPilot specialist for reviewing engineering findings."""

from .base import AgentResult, BaseAgent


class ReviewAgent(BaseAgent):
    """Recognizes requests to review code, findings, or proposed fixes."""

    name = "review_agent"

    KEYWORDS=(
        "review",
        "review code",
        "review this change",
        "review the diff",
        "code review",
        "review the findings",
        "check the proposed fix",
        "check for risks",
        "security review",
        "validate the solution",
        "verify the fix",
    )

    def can_handle(self, task: str) -> bool:
        """Return whether the request appears to need a review."""
        normalized = task.casefold()
        return any(keyword in normalized for keyword in self.KEYWORDS)

    def run(self, task: str) -> AgentResult:
        """Prepare a review task for the orchestrator."""
        if not task or not task.strip():
            return AgentResult(
                agent_name=self.name,
                task=task,
                success=False,
                output="No review task was provided.",
            )

        return AgentResult(
            agent_name=self.name,
            task=task,
            success=True,
            output=(
                "Review task accepted. Check the available source "
                "evidence, test results, correctness, security risks, "
                "and potential regressions. Separate verified findings "
                "from assumptions and never claim tests passed without "
                "actual test evidence."
            ),
        )
