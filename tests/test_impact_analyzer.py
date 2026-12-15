from app.repo_intelligence.impact_analyzer import analyze_change_impact


def test_impact_analysis_finds_reverse_importer(tmp_path):
    (tmp_path / "core.py").write_text("def calculate(): return 1\n", encoding="utf-8")
    (tmp_path / "consumer.py").write_text("import core\n", encoding="utf-8")

    result = analyze_change_impact(str(tmp_path), "core.py")

    assert result["matched_files"] == ["core.py"]
    assert "consumer.py" in result["directly_affected"]


def test_impact_analysis_reports_missing_target(tmp_path):
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")
    result = analyze_change_impact(str(tmp_path), "not_found.py")
    assert result["message"].startswith("No exact")
