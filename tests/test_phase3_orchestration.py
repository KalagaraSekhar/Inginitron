from app.agents.orchestrator import Orchestrator


def test_compound_debug_review_and_code_request_builds_ordered_plan():
    plan = Orchestrator().plan_task(
       "Debug the authentication crash, review the fix, and explain code in app/devpilot.py"
    )
    assert plan.is_compound
    assert plan.specialist_names == (
        "debug_agent", "review_agent", "code_analyst"
    )
    guidance = plan.to_guidance()
    assert "Step 1 — debug_agent" in guidance
    assert "Step 2 — review_agent" in guidance
    assert "no investigation" in guidance.lower()


def test_single_specialist_routing_keeps_existing_priority():
    agent = Orchestrator().select_agent(
        "Review why the authentication code crashes"
    )
    assert agent is not None
    assert agent.name == "debug_agent"


def test_compound_guidance_names_all_matching_specialists():
    result = Orchestrator().get_guidance(
        "Debug the failing test and review the proposed fix"
    )
    assert result.success
    assert result.agent_name == "debug_agent+review_agent"
    assert "debug_agent" in result.output
    assert "review_agent" in result.output
    assert "human-approval" in result.output


def test_unknown_task_returns_empty_plan():
    plan = Orchestrator().plan_task("Tell me a joke")
    assert plan.assignments == ()
    assert not plan.is_compound


def test_empty_task_returns_empty_plan():
    assert Orchestrator().plan_task("  ").assignments == ()


def test_specialist_exception_is_reported_as_guidance_failure():
    from app.agents.base import BaseAgent

    class BrokenAgent(BaseAgent):
        name = "broken"

        def can_handle(self, task):
            return True

        def run(self, task):
            raise RuntimeError("specialist unavailable")

    plan = Orchestrator(agents=[BrokenAgent()]).plan_task("do this task")
    assert len(plan.assignments) == 1
    assert "guidance unavailable" in plan.assignments[0].guidance
