from app.repo_intelligence.analyzer import analyze_repository


def test_analyzer_extracts_functions_imports_and_calls(tmp_path):
    (tmp_path / "helper.py").write_text(
        "def greet():\n    return 'hi'\n", encoding="utf-8"
    )
    (tmp_path / "main.py").write_text(
        "import helper\n\ndef run():\n    helper.greet()\n",
        encoding="utf-8",
    )

    result = analyze_repository(tmp_path)

    assert set(result.files_analyzed) == {"helper.py", "main.py"}
    assert any(edge.target == "helper" for edge in result.imports)
    assert any(edge.target_name == "greet" for edge in result.calls)
    assert any(symbol.name == "run" for symbol in result.symbols)


def test_analyzer_reports_syntax_errors_without_crashing(tmp_path):
    (tmp_path / "broken.py").write_text("def nope(:\n", encoding="utf-8")
    result = analyze_repository(tmp_path)
    assert result.errors
    assert "SyntaxError" in result.errors[0]


def test_analyzer_ignores_generated_directories(tmp_path):
    generated = tmp_path / ".venv"
    generated.mkdir()
    (generated / "ignored.py").write_text("x = 1", encoding="utf-8")
    (tmp_path / "kept.py").write_text("x = 2", encoding="utf-8")
    result = analyze_repository(tmp_path)
    assert result.files_analyzed == ["kept.py"]
