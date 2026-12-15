from __future__ import annotations

from collections import defaultdict

from .analyzer import analyze_repository
from .models import RepositoryAnalysis


def build_dependency_graph(project_root: str) -> dict:
    """Return local Python module import relationships and unresolved imports."""
    analysis = analyze_repository(project_root)
    modules = {}
    for file_path in analysis.files_analyzed:
        module = file_path[:-3].replace("/", ".")
        if module.endswith(".__init__"):
            module = module[:-9]
        modules[module] = file_path

    edges = []
    external = []
    for item in analysis.imports:
        source_module = item.source[:-3].replace("/", ".")
        if source_module.endswith(".__init__"):
            source_module = source_module[:-9]
        matches = [
            (module, path) for module, path in modules.items()
            if item.target == module or item.target.startswith(module + ".")
            or module.startswith(item.target + ".")
        ]
        if matches:
            # Prefer the most specific local module match.
            target_module, target_file = max(matches, key=lambda pair: len(pair[0]))
            edges.append({
                "source": source_module,
                "source_file": item.source,
                "target": target_module,
                "target_file": target_file,
                "line": item.line,
                "kind": item.kind,
            })
        else:
            external.append({
                "source_file": item.source,
                "target": item.target,
                "line": item.line,
                "kind": item.kind,
            })
    return {
        "files_analyzed": analysis.files_analyzed,
        "edges": edges,
        "external_or_unresolved_imports": external,
        "errors": analysis.errors,
        "scope": "Python static imports only; dynamic imports are not resolved.",
    }


def format_dependency_report(graph: dict) -> str:
    lines = ["REPOSITORY DEPENDENCY MAP", f"Files analyzed: {len(graph['files_analyzed'])}"]
    lines.append(f"Local dependency edges: {len(graph['edges'])}")
    for edge in graph["edges"][:100]:
        lines.append(
            f"- {edge['source_file']}:{edge['line']} -> "
            f"{edge['target_file']} ({edge['kind']})"
        )
    lines.append(
        f"External/unresolved imports: {len(graph['external_or_unresolved_imports'])}"
    )
    for item in graph["external_or_unresolved_imports"][:30]:
        lines.append(f"- {item['source_file']}:{item['line']} -> {item['target']}")
    lines.append(graph["scope"])
    if graph["errors"]:
        lines.append("Analysis errors:")
        lines.extend(f"- {error}" for error in graph["errors"][:20])
    return "\n".join(lines)
