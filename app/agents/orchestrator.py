"""Coordinate DevPilot specialist guidance for compound engineering tasks."""
from dataclasses import dataclass

from .base import AgentResult, BaseAgent
from .code_analyst import CodeAnalystAgent
from .debug_agent import DebugAgent
from .research_agent import ResearchAgent
from .review_agent import ReviewAgent


@dataclass(frozen=True)
class SpecialistAssignment:
    """One specialist's planned contribution."""

    agent_name: str
    task: str
    guidance: str


@dataclass(frozen=True)
class OrchestrationPlan:
    """A transparent plan; it does not claim that work has been executed."""

    task: str
    assignments: tuple[SpecialistAssignment, ...]

    @property
    def specialist_names(self) -> tuple[str, ...]:
        return tuple(item.agent_name for item in self.assignments)

    @property
    def is_compound(self) -> bool:
        return len(self.assignments) > 1

    def to_guidance(self) -> str:
        if not self.assignments:
            return "No specialist matched. Continue with existing DevPilot tools."
        sections = [
            "Engineering plan prepared. Specialists provide guidance only; "
            "no investigation, test, or file modification has been performed "
            "by this planning step."
        ]
        for index, item in enumerate(self.assignments, start=1):
            sections.append(
                f"Step {index} — {item.agent_name}:\n"
                f"Task: {item.task}\nGuidance: {item.guidance}"
            )
        sections.append(
            "Execution protocol: use existing DevPilot tools to gather source "
            "evidence; pass findings between steps; distinguish verified facts "
            "from hypotheses; run relevant tests when useful; do not modify "
            "files or bypass the existing human-approval patch workflow."
        )
        return "\n\n".join(sections)


class Orchestrator:
    """Route simple tasks and plan compound tasks across specialists."""

    def __init__(self, agents: list[BaseAgent] | None = None):
        # Keep debugging priority for legacy single-agent routing.
        self.agents = agents if agents is not None else [
            DebugAgent(), ReviewAgent(), ResearchAgent(), CodeAnalystAgent()
        ]

    def select_agent(self, task: str) -> BaseAgent | None:
        """Select the first matching specialist (legacy behavior)."""
        if not task or not task.strip():
            return None
        for agent in self.agents:
            if agent.can_handle(task):
                return agent
        return None

    def plan_task(self, task: str) -> OrchestrationPlan:
        """Collect guidance from every matching specialist in priority order."""
        if not task or not task.strip():
            return OrchestrationPlan(task=task, assignments=())

        assignments = []
        for agent in self.agents:
            try:
                if not agent.can_handle(task):
                    continue
                result = agent.run(task)
                guidance = (
                    result.output if result.success
                    else f"Specialist could not prepare guidance: {result.output}"
                )
                assignments.append(SpecialistAssignment(
                    agent_name=agent.name,
                    task=result.task,
                    guidance=guidance,
                ))
            except Exception as error:
                assignments.append(SpecialistAssignment(
                    agent_name=agent.name,
                    task=task,
                    guidance=f"Specialist guidance unavailable: {error}",
                ))
        return OrchestrationPlan(task=task, assignments=tuple(assignments))

    def run(self, task: str) -> AgentResult:
        """Preserve the established single-specialist result contract."""
        agent = self.select_agent(task)
        if agent is None:
            return AgentResult(
                agent_name="orchestrator",
                task=task,
                success=False,
                output=(
                    "No specialist matched this task. Try describing whether "
                    "you want code analysis, debugging, repository research, "
                    "or a review."
                ),
            )
        try:
            return agent.run(task)
        except Exception as error:
            return AgentResult(
                agent_name=agent.name,
                task=task,
                success=False,
                output=f"Specialist agent failed: {error}",
            )

    def get_guidance(self, task: str) -> AgentResult:
        """Coordinate compound requests and preserve legacy fallback behavior."""
        plan = self.plan_task(task)
        if plan.is_compound:
            return AgentResult(
                agent_name="+".join(plan.specialist_names),
                task=task,
                success=True,
                output=plan.to_guidance(),
            )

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
                "Continue using the existing DevPilot tools. Gather evidence "
                "before making claims, distinguish verified facts from "
                "assumptions, and preserve all existing safety requirements."
            ),
        )
