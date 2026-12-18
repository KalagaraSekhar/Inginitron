
from app.agents.base import AgentResult, BaseAgent
from app.agents.code_analyst import CodeAnalystAgent
from app.agents.debug_agent import DebugAgent
from app.agents.research_agent import ResearchAgent
from app.agents.review_agent import ReviewAgent
from app.agents.orchestrator import Orchestrator
from types import SimpleNamespace
import app.devpilot as devpilot
import pytest

@pytest.fixture(autouse=True)
def use_ollama_provider_for_tests(monkeypatch):
    monkeypatch.setenv("DEV_PILOT_PROVIDER", "ollama")
class ExampleAgent(BaseAgent):
    name = "example"

    def can_handle(self, task: str) -> bool:
        return "example" in task.lower()

    def run(self, task: str) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            task=task,
            success=True,
            output="Example task completed.",
        )


def test_agent_result_stores_standard_fields():
    result = AgentResult(
        agent_name="example",
        task="inspect code",
        success=True,
        output="No issues found.",
    )

    assert result.agent_name == "example"
    assert result.task == "inspect code"
    assert result.success is True
    assert result.output == "No issues found."


def test_base_agent_interface_can_be_implemented():
    agent = ExampleAgent()

    assert agent.can_handle("run an example task")
    assert not agent.can_handle("debug authentication")

    result = agent.run("run an example task")

    assert result.success
    assert result.agent_name == "example"

def test_code_analyst_recognizes_code_questions():
    agent = CodeAnalystAgent()

    assert agent.can_handle("Explain code in app/devpilot.py")
    assert agent.can_handle("Where is the authentication function?")
    assert not agent.can_handle(
        "The application crashes on startup"
    )


def test_code_analyst_returns_structured_result():
    agent = CodeAnalystAgent()
    result = agent.run("Explain code in app/devpilot.py")

    assert result.agent_name == "code_analyst"
    assert result.success is True
    assert result.task == "Explain code in app/devpilot.py"
    assert "project files" in result.output


def test_code_analyst_rejects_empty_task():
    agent = CodeAnalystAgent()
    result = agent.run("   ")

    assert result.success is False
    assert "No code-analysis task" in result.output


def test_debug_agent_recognizes_debugging_requests():
    agent = DebugAgent()

    assert agent.can_handle("Debug the authentication failure")
    assert agent.can_handle("Why does the application crash?")
    assert agent.can_handle("The test failure occurs on startup")
    assert not agent.can_handle("Explain code structure")


def test_debug_agent_returns_structured_result():
    agent = DebugAgent()
    result = agent.run("Debug the authentication failure")

    assert result.agent_name == "debug_agent"
    assert result.success is True
    assert result.task == "Debug the authentication failure"
    assert "source files" in result.output


def test_debug_agent_rejects_empty_task():
    agent = DebugAgent()
    result = agent.run("   ")

    assert result.success is False
    assert "No debugging task" in result.output


def test_research_agent_recognizes_research_requests():
    agent = ResearchAgent()

    assert agent.can_handle("Search the repository for authentication")
    assert agent.can_handle("Find documentation for the project")
    assert not agent.can_handle("Debug the application crash")


def test_research_agent_returns_structured_result():
    agent = ResearchAgent()
    result = agent.run("Search the repository for authentication")

    assert result.agent_name == "research_agent"
    assert result.success is True
    assert result.task == "Search the repository for authentication"
    assert "local RAG" in result.output


def test_research_agent_rejects_empty_task():
    agent = ResearchAgent()
    result = agent.run("   ")

    assert result.success is False
    assert "No research task" in result.output


def test_review_agent_recognizes_review_requests():
    agent = ReviewAgent()

    assert agent.can_handle("Review this code change")
    assert agent.can_handle("Check the proposed fix for risks")
    assert not agent.can_handle("Debug the application crash")


def test_review_agent_returns_structured_result():
    agent = ReviewAgent()
    result = agent.run("Review this code change")

    assert result.agent_name == "review_agent"
    assert result.success is True
    assert result.task == "Review this code change"
    assert "security risks" in result.output


def test_review_agent_rejects_empty_task():
    agent = ReviewAgent()
    result = agent.run("   ")

    assert result.success is False
    assert "No review task" in result.output


def test_orchestrator_routes_review_requests():
    orchestrator = Orchestrator()

    agent = orchestrator.select_agent("Review this code change")

    assert agent is not None
    assert agent.name == "review_agent"


def test_orchestrator_routes_debug_requests():
    orchestrator = Orchestrator()

    agent = orchestrator.select_agent("Debug the authentication failure")

    assert agent is not None
    assert agent.name == "debug_agent"


def test_orchestrator_handles_unknown_tasks():
    orchestrator = Orchestrator()

    result = orchestrator.run("Tell me a joke")

    assert result.success is False
    assert result.agent_name == "orchestrator"
    assert "No specialist matched" in result.output


def test_orchestrator_handles_specialist_errors():
    class BrokenAgent(BaseAgent):
        name = "broken"

        def can_handle(self, task: str) -> bool:
            return True

        def run(self, task: str) -> AgentResult:
            raise RuntimeError("Simulated failure")

    orchestrator = Orchestrator(agents=[BrokenAgent()])
    result = orchestrator.run("test task")

    assert result.success is False
    assert result.agent_name == "broken"
    assert "Simulated failure" in result.output


def test_run_agent_passes_specialist_guidance_to_ollama(monkeypatch):
    captured = {}

    def fake_chat(**kwargs):
        captured["messages"] = kwargs["messages"]
        return SimpleNamespace(
            message=SimpleNamespace(
                content="Code analysis completed.",
                tool_calls=[],
            )
        )

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(
        devpilot,
        "discover_mcp_tools",
        lambda: [],
    )

    messages = [
        {
            "role": "system",
            "content": devpilot.SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": "Explain code structure in app/devpilot.py",
        },
    ]

    answer = devpilot.run_agent(messages)

    assert answer == "Code analysis completed."

    model_messages = captured["messages"]
    guidance = model_messages[1]["content"]

    assert "Current specialist: code_analyst" in guidance
    assert "Specialist guidance:" in guidance
    assert "Use existing tools" in guidance


def test_run_agent_does_not_modify_persistent_history(monkeypatch):
    def fake_chat(**kwargs):
        return SimpleNamespace(
            message=SimpleNamespace(
                content="Done.",
                tool_calls=[],
            )
        )

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(
        devpilot,
        "discover_mcp_tools",
        lambda: [],
    )

    messages = [
        {
            "role": "system",
            "content": devpilot.SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": "Review this code change",
        },
    ]

    original_messages = [message.copy() for message in messages]

    answer = devpilot.run_agent(messages)

    assert answer == "Done."
    assert messages == original_messages
    assert len(messages) == 2
    assert not any(
        "Current specialist:" in message.get("content", "")
        for message in messages
    )


def test_run_agent_handles_multiple_tool_rounds(monkeypatch):
    captured_requests = []
    tool_executions = []

    def fake_search_code(query):
        tool_executions.append(query)
        return "Found function authenticate_user in app/auth.py"

    def fake_chat(**kwargs):
        captured_requests.append(
            [message.copy() if isinstance(message, dict) else message
             for message in kwargs["messages"]]
        )

        if len(captured_requests) == 1:
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="",
                    tool_calls=[
                        SimpleNamespace(
                            function=SimpleNamespace(
                                name="search_code",
                                arguments={"query": "authenticate_user"},
                            )
                        )
                    ],
                )
            )

        return SimpleNamespace(
            message=SimpleNamespace(
                content="The function is in app/auth.py.",
                tool_calls=[],
            )
        )

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(devpilot, "discover_mcp_tools", lambda: [])
    monkeypatch.setitem(
        devpilot.AVAILABLE_TOOLS,
        "search_code",
        fake_search_code,
    )

    messages = [
        {"role": "system", "content": devpilot.SYSTEM_PROMPT},
        {"role": "user", "content": "Find authenticate_user in the codebase"},
    ]
    original_messages = [message.copy() for message in messages]

    answer = devpilot.run_agent(messages)

    assert answer == "The function is in app/auth.py."
    assert tool_executions == ["authenticate_user"]
    assert len(captured_requests) == 2

    second_request = captured_requests[1]
    assert any(
        message.get("role") == "tool"
        and "Found function authenticate_user" in message.get("content", "")
        for message in second_request
        if isinstance(message, dict)
    )

    assert messages == original_messages




def test_run_agent_stops_repeated_known_tool_call(monkeypatch):
    from types import SimpleNamespace

    calls = []
    tool_executions = []

    def make_tool_call():
        return SimpleNamespace(
            function=SimpleNamespace(
                name="list_project_files",
                arguments={},
            )
        )

    def fake_list_project_files():
        tool_executions.append("list_project_files")
        return ".gitignore\napp/devpilot.py"

    def fake_chat(**kwargs):
        calls.append(kwargs)

        # First two calls: the model requests the same tool.
        if len(calls) <= 2:
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="",
                    tool_calls=[make_tool_call()],
                )
            )

        # Third call: generate_final_answer() returns a final answer.
        return SimpleNamespace(
            message=SimpleNamespace(
                content=(
                    "The project files are .gitignore "
                    "and app/devpilot.py."
                ),
                tool_calls=[],
            )
        )

    monkeypatch.setattr(
        devpilot.ollama,
        "chat",
        fake_chat,
    )
    monkeypatch.setattr(
        devpilot,
        "discover_mcp_tools",
        lambda: [],
    )
    monkeypatch.setitem(
        devpilot.AVAILABLE_TOOLS,
        "list_project_files",
        fake_list_project_files,
    )

    answer = devpilot.run_agent([
        {
            "role": "system",
            "content": devpilot.SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": "List the project files",
        },
    ])

    assert isinstance(answer, str)
    assert ".gitignore" in answer
    assert "app/devpilot.py" in answer

    # The repeated tool must not execute twice.
    assert len(tool_executions) == 1

    # Two tool-call responses and one final-answer inference.
    assert len(calls) == 3




def test_research_agent_recognizes_codebase_search():
    agent = ResearchAgent()

    assert agent.can_handle(
        "Find authenticate_user in the codebase"
    )


def test_orchestrator_preserves_failure_reason_in_fallback():
    class BrokenAgent(BaseAgent):
        name = "broken"

        def can_handle(self, task: str) -> bool:
            return True

        def run(self, task: str) -> AgentResult:
            raise RuntimeError("Simulated specialist failure")

    orchestrator = Orchestrator(agents=[BrokenAgent()])

    result = orchestrator.get_guidance("Investigate this request")

    assert result.success is True
    assert result.agent_name == "general"
    assert "Simulated specialist failure" in result.output
    assert "existing DevPilot tools" in result.output

def test_orchestrator_prioritizes_debugging_over_general_review():
    orchestrator = Orchestrator()

    agent = orchestrator.select_agent(
        "Review why the authentication code crashes"
    )

    assert agent is not None
    assert agent.name == "debug_agent"

def test_orchestrator_routes_repository_crash_to_debugger():
    orchestrator = Orchestrator()

    agent = orchestrator.select_agent(
        "Find in the codebase why authentication crashes"
    )

    assert agent is not None
    assert agent.name == "debug_agent"


def test_run_agent_stops_at_maximum_tool_rounds(monkeypatch):
    from types import SimpleNamespace

    calls = []

    def fake_chat(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            message=SimpleNamespace(
                content="",
                tool_calls=[
                    SimpleNamespace(
                        function=SimpleNamespace(
                            name="unknown_test_tool",
                            arguments={},
                        )
                    )
                ],
            )
        )

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(devpilot, "discover_mcp_tools", lambda: [])

    answer = devpilot.run_agent([
        {"role": "system", "content": devpilot.SYSTEM_PROMPT},
        {"role": "user", "content": "Investigate a test issue"},
    ])

    assert "maximum number of tool rounds" in answer
    assert len(calls) == 2


def test_run_agent_returns_unknown_tool_error_to_model(monkeypatch):
    from types import SimpleNamespace

    captured_requests = []

    def fake_chat(**kwargs):
        captured_requests.append(list(kwargs["messages"]))

        if len(captured_requests) == 1:
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="",
                    tool_calls=[
                        SimpleNamespace(
                            function=SimpleNamespace(
                                name="unknown_test_tool",
                                arguments={},
                            )
                        )
                    ],
                )
            )

        return SimpleNamespace(
            message=SimpleNamespace(
                content="The tool error was handled.",
                tool_calls=[],
            )
        )

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(devpilot, "discover_mcp_tools", lambda: [])

    answer = devpilot.run_agent([
        {"role": "system", "content": devpilot.SYSTEM_PROMPT},
        {"role": "user", "content": "Investigate a test issue"},
    ])

    assert answer == "The tool error was handled."
    assert any(
        message.get("role") == "tool"
        and "Unknown tool requested" in message.get("content", "")
        for message in captured_requests[1]
        if isinstance(message, dict)
    )


def test_run_agent_returns_mcp_failure_to_model(monkeypatch):
    from types import SimpleNamespace

    captured_requests = []

    mcp_tools = [{
        "type": "function",
        "function": {
            "name": "test_mcp_tool",
            "description": "A test MCP tool",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    }]

    def fake_chat(**kwargs):
        captured_requests.append(list(kwargs["messages"]))

        if len(captured_requests) == 1:
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="",
                    tool_calls=[
                        SimpleNamespace(
                            function=SimpleNamespace(
                                name="test_mcp_tool",
                                arguments={},
                            )
                        )
                    ],
                )
            )

        return SimpleNamespace(
            message=SimpleNamespace(
                content="The MCP failure was handled.",
                tool_calls=[],
            )
        )

    def fail_mcp_tool(tool_name, arguments):
        raise RuntimeError("Simulated MCP failure")

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(
        devpilot, "discover_mcp_tools", lambda: mcp_tools
    )
    monkeypatch.setattr(
        devpilot, "execute_mcp_tool", fail_mcp_tool
    )

    answer = devpilot.run_agent([
        {"role": "system", "content": devpilot.SYSTEM_PROMPT},
        {"role": "user", "content": "Research a repository issue"},
    ])

    assert answer == "The MCP failure was handled."
    assert any(
        message.get("role") == "tool"
        and "Simulated MCP failure" in message.get("content", "")
        for message in captured_requests[1]
        if isinstance(message, dict)
    )

def test_run_agent_stops_at_maximum_tool_rounds_with_unique_calls(monkeypatch):
    from types import SimpleNamespace

    calls = []

    def fake_chat(**kwargs):
        calls.append(kwargs)

        # The final-answer request should not produce another tool call.
        if len(calls) == 10:
            return SimpleNamespace(
                message=SimpleNamespace(
                    content="",
                    tool_calls=[],
                )
            )

        # Give every tool call different arguments so duplicate-call
        # detection does not stop the agent early.
        return SimpleNamespace(
            message=SimpleNamespace(
                content="",
                tool_calls=[
                    SimpleNamespace(
                        function=SimpleNamespace(
                            name="unknown_test_tool",
                            arguments={"round": len(calls)},
                        )
                    )
                ],
            )
        )

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)
    monkeypatch.setattr(devpilot, "discover_mcp_tools", lambda: [])

    answer = devpilot.run_agent([
        {"role": "system", "content": devpilot.SYSTEM_PROMPT},
        {"role": "user", "content": "Investigate a test issue"},
    ])

    assert "maximum number of tool rounds" in answer.lower()
    assert len(calls) == 10


def test_run_agent_handles_greeting_without_tools(monkeypatch):
    def unexpected_chat(**kwargs):
        raise AssertionError(
            "A simple greeting should not invoke the model."
        )

    monkeypatch.setattr(
        devpilot.ollama,
        "chat",
        unexpected_chat,
    )
    monkeypatch.setattr(
        devpilot,
        "discover_mcp_tools",
        lambda: [],
    )

    answer = devpilot.run_agent([
        {
            "role": "system",
            "content": devpilot.SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": "Hi DevPilot! What can you help me with?",
        },
    ])

    assert "INGINITRON" in answer
    assert "intelligent engineering assistant" in answer
    assert "understand repositories" in answer


def test_run_agent_handles_empty_model_response(monkeypatch):
    from app import devpilot

    class FakeMessage:
        content = None
        tool_calls = []

    class FakeResponse:
        message = FakeMessage()

    def fake_chat(**kwargs):
        return FakeResponse()

    monkeypatch.setattr(devpilot.ollama, "chat", fake_chat)

    answer = devpilot.run_agent([
        {
            "role": "user",
            "content": "What does run_tests() do?",
        }
    ])

    assert isinstance(answer, str)
    assert answer == "I couldn't generate a response."


def test_run_agent_falls_back_to_ollama_when_gemini_fails_before_tools(
    monkeypatch,
):
    monkeypatch.setenv("DEV_PILOT_PROVIDER", "gemini")

    import app.gemini_provider as gemini_provider

    gemini_calls = []
    ollama_calls = []

    def failing_gemini(**kwargs):
        gemini_calls.append(kwargs)
        raise RuntimeError("Simulated Gemini outage")

    def successful_ollama(**kwargs):
        ollama_calls.append(kwargs)
        return SimpleNamespace(
            message=SimpleNamespace(
                content="Ollama fallback successful.",
                tool_calls=[],
            )
        )

    monkeypatch.setattr(
        gemini_provider,
        "run_gemini_agent",
        failing_gemini,
    )
    monkeypatch.setattr(
        devpilot.ollama,
        "chat",
        successful_ollama,
    )
    monkeypatch.setattr(
        devpilot,
        "discover_mcp_tools",
        lambda: [],
    )

    answer = devpilot.run_agent([
        {
            "role": "system",
            "content": devpilot.SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": "Explain the authentication architecture.",
        },
    ])

    assert len(gemini_calls) == 1
    assert len(ollama_calls) >= 1
    assert answer == "Ollama fallback successful."
