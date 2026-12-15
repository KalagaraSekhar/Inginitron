from app.quality_intelligence.quality import analyze_code_quality
from app.quality_intelligence.security import scan_security_patterns
from app.quality_intelligence.testing import analyze_test_mapping
from app.quality_intelligence.review import run_quality_review


def test_quality_flags_long_function_and_complexity(tmp_path):
    body = "def complicated(x):\n"
    body += "    if x:\n        x += 1\n"
    body += "    " + "\n    ".join(f"if x == {i}: x += 1" for i in range(12)) + "\n"
    body += "    return x\n"
    (tmp_path / "sample.py").write_text(body, encoding="utf-8")

    result = analyze_code_quality(str(tmp_path), long_function_lines=10, complexity_threshold=5)
    rules = {item["rule"] for item in result["findings"]}
    assert "long_function" in rules
    assert "high_complexity" in rules


def test_security_scan_detects_eval_and_pickle(tmp_path):
    (tmp_path / "unsafe.py").write_text(
        "import pickle\neval(user_input)\npickle.loads(blob)\n",
        encoding="utf-8",
    )
    result = scan_security_patterns(str(tmp_path))
    rules = {item["rule"] for item in result["findings"]}
    assert "dynamic_code_execution" in rules
    assert "unsafe_deserialization" in rules


def test_test_mapping_is_explicitly_heuristic(tmp_path):
    (tmp_path / "service.py").write_text("def run(): return 1\n", encoding="utf-8")
    (tmp_path / "test_service.py").write_text(
        "def test_run(): assert True\n", encoding="utf-8"
    )
    result = analyze_test_mapping(str(tmp_path))
    assert result["test_files"] == 1
    assert result["test_functions"] == 1
    assert result["mappings"][0]["matching_test_file_found"] is True
    assert "not measured code coverage" in result["scope"]


def test_quality_review_combines_read_only_reports(tmp_path):
    (tmp_path / "main.py").write_text("def main(): return 1\n", encoding="utf-8")
    result = run_quality_review(str(tmp_path))
    assert set(result) == {"quality", "security", "testing", "review_scope"}


def test_security_classifies_test_code_eval_as_test_not_production(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_scanner.py").write_text(
        "def test_eval_detection():\n    eval(user_input)\n", encoding="utf-8"
    )
    result = scan_security_patterns(str(tmp_path))
    finding = next(x for x in result["findings"] if x["rule"] == "dynamic_code_execution")
    assert finding["context"] == "test_code"
    assert finding["severity"] == "high"
    assert finding["user_input"] == "possible_user_input_hint"


def test_security_classifies_eval_inside_string_as_fixture(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_fixture.py").write_text(
        "SOURCE = \"def bad(user_input):\\n    eval(user_input)\\n\"\n", encoding="utf-8"
    )
    result = scan_security_patterns(str(tmp_path))
    assert not any(x["rule"] == "dynamic_code_execution" for x in result["findings"])
    fixture = next(x for x in result["findings"] if x["rule"] == "dynamic_code_execution_fixture")
    assert fixture["context"] == "string_fixture"
    assert fixture["severity"] == "info"


def test_security_treats_literal_eval_as_informational_not_eval(tmp_path):
    (tmp_path / "parser.py").write_text(
        "import ast\nvalue = ast.literal_eval(node.value)\n", encoding="utf-8"
    )
    result = scan_security_patterns(str(tmp_path))
    assert not any(x["rule"] == "dynamic_code_execution" for x in result["findings"])
    finding = next(x for x in result["findings"] if x["rule"] == "safe_literal_parser_usage")
    assert finding["severity"] == "info"
    assert finding["symbol"] == "ast.literal_eval()"


def test_security_classifies_literal_subprocess_argv_as_informational(tmp_path):
    (tmp_path / "runner.py").write_text(
        "import subprocess\nsubprocess.run([sys.executable, '-m', 'pytest', '-q'], check=False)\n",
        encoding="utf-8",
    )
    result = scan_security_patterns(str(tmp_path))
    finding = next(x for x in result["findings"] if x["rule"] == "subprocess_literal_argv")
    assert finding["severity"] == "info"
    assert finding["context"] == "production_code"
    assert finding["user_input"] == "not_established"


def test_security_flags_shell_true_and_marks_input_hint(tmp_path):
    (tmp_path / "runner.py").write_text(
        "import subprocess\nsubprocess.Popen(request.command, shell=True)\n",
        encoding="utf-8",
    )
    result = scan_security_patterns(str(tmp_path))
    finding = next(x for x in result["findings"] if x["rule"] == "subprocess_shell_enabled")
    assert finding["severity"] == "high"
    assert finding["user_input"] == "possible_user_input_hint"
