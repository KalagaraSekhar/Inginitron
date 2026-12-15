from app.repo_intelligence.dependency_graph import build_dependency_graph


def test_dependency_graph_resolves_local_imports(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "service.py").write_text("def run(): pass\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("from pkg import service\n", encoding="utf-8")

    graph = build_dependency_graph(str(tmp_path))

    assert graph["edges"]
    assert any(edge["target_file"] == "pkg/service.py" for edge in graph["edges"])
    assert "dynamic imports" in graph["scope"]
