
from app import rag


def test_find_python_function_returns_actual_function(tmp_path, monkeypatch):
    demo = tmp_path / "demo_app"
    demo.mkdir()

    auth_file = demo / "auth.py"
    auth_file.write_text(
        'EXPECTED_TOKEN = "devpilot-demo-token"\n\n'
        "def authenticate(authorization_header):\n"
        "    if not authorization_header:\n"
        "        return 401\n"
        '    if authorization_header.startswith("Bearer "):\n'
        '        token = authorization_header.split("Bearer ")[1]\n'
        "        if token == EXPECTED_TOKEN:\n"
        "            return 200\n"
        "    return 401\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)

    result = rag.find_python_function("authenticate")

    assert "authenticate" in result
    assert "demo_app/auth.py" in result.replace("\\", "/")
    assert "EXPECTED_TOKEN" in result



def test_find_python_function_reports_nonexistent_function(
    tmp_path, monkeypatch
):
    demo = tmp_path / "demo_app"
    demo.mkdir()

    (demo / "auth.py").write_text(
        "def authenticate(header):\n"
        "    return 401\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(rag, "PROJECT_ROOT", tmp_path)

    result = rag.find_python_function("parse_authorization_header")

    assert "parse_authorization_header" in result
    assert "was found" in result.lower()

def test_ask_project_extracts_function_named_authenticate(monkeypatch):
    captured = {}

    def fake_find(name):
        captured["name"] = name
        return (
            "Source: demo_app/auth.py, lines 4-15\n"
            "def authenticate(authorization_header):\n"
            "    if not authorization_header:\n"
            "        return 401\n"
            "    return 200"
        )

    monkeypatch.setattr(rag, "find_python_function", fake_find)

    result = rag.ask_project(
        "Find the Python function named authenticate and explain what it does."
    )

    assert captured["name"] == "authenticate"
    assert "demo_app/auth.py" in result
    assert "authenticate" in result
    assert "Grounding requirements" in result
    assert "Do not invent" in result


def test_ask_project_reports_nonexistent_named_function(monkeypatch):
    captured = {}

    def fake_find(name):
        captured["name"] = name
        return f"No Python function named '{name}' was found."

    def unexpected_chat(**kwargs):
        raise AssertionError(
            "The model should not be called for a nonexistent function."
        )

    monkeypatch.setattr(rag, "find_python_function", fake_find)
    monkeypatch.setattr(rag.ollama, "chat", unexpected_chat)

    result = rag.ask_project(
        "Explain the function named authenticate_user."
    )

    assert captured["name"] == "authenticate_user"
    assert result == (
        "No Python function named 'authenticate_user' was found."
    )

def test_ask_project_routes_what_does_function_do_to_source(monkeypatch):
    captured = {}

    def fake_find(name):
        captured["name"] = name
        return (
            "Source: demo_app/auth.py\n"
            "Function: authenticate\n"
            "Current source lines: 4-15\n"
            "def authenticate(authorization_header):\n"
            "    if not authorization_header:\n"
            "        return 401\n"
            "    return 200"
        )

    def unexpected_retrieval(*args, **kwargs):
        raise AssertionError(
            "Explicit function questions should use source lookup."
        )

    monkeypatch.setattr(rag, "find_python_function", fake_find)
    monkeypatch.setattr(rag, "retrieve_context", unexpected_retrieval)

    result = rag.ask_project("What does authenticate do?")

    assert captured["name"] == "authenticate"
    assert "demo_app/auth.py" in result
    assert "Current source lines: 4-15" in result
    assert "authorization_header" in result

def test_ask_project_prompt_enforces_source_grounding(monkeypatch):
    captured = {}

    def fake_find(name):
        captured["name"] = name
        return (
            "Source: app/devpilot.py\n"
            "Function: run_tests\n"
            "Current source lines: 543-580\n"
            "def run_tests():\n"
            "    result = subprocess.run(\n"
            "        [sys.executable, '-m', 'pytest', '-q'],\n"
            "        cwd=PROJECT_ROOT,\n"
            "        capture_output=True,\n"
            "        text=True,\n"
            "        timeout=120,\n"
            "    )\n"
            "    return f'Exit code: {result.returncode}'\n"
        )

    monkeypatch.setattr(rag, "find_python_function", fake_find)

    result = rag.ask_project("Explain run_tests()")

    assert captured["name"] == "run_tests"
    assert "Grounding requirements" in result
    assert "Do not invent" in result
    assert "source paths and line ranges" in result
    assert "subprocess.run" in result
    assert "pytest" in result