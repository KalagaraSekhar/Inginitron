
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

