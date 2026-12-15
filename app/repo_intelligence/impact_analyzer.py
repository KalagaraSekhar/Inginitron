from __future__ import annotations

from collections import defaultdict, deque

from .analyzer import analyze_repository
from .dependency_graph import build_dependency_graph


def analyze_change_impact(project_root: str, target: str, max_depth: int = 3) -> dict:
    """Find likely reverse import/call dependencies for a file or Python symbol."""
    if not isinstance(max_depth, int) or not 1 <= max_depth <= 8:
        raise ValueError("max_depth must be between 1 and 8")
    analysis = analyze_repository(project_root)
    target = target.replace("\\", "/").strip()
    file_names = set(analysis.files_analyzed)

    matched_files = {item for item in file_names if item == target or item.endswith("/" + target)}
    matched_symbols = {
        item.qualified_name for item in analysis.symbols
        if item.name == target or item.qualified_name == target
    }
    if not matched_files and not matched_symbols:
        return {
            "target": target, "matched_files": [], "matched_symbols": [],
            "directly_affected": [], "transitively_affected": [],
            "unresolved_calls": [], "message": "No exact file or Python symbol match was found.",
        }

    graph = build_dependency_graph(project_root)
    reverse_imports = defaultdict(set)
    for edge in graph["edges"]:
        reverse_imports[edge["target_file"]].add(edge["source_file"])

    reverse_calls = defaultdict(set)
    unresolved = []
    for call in analysis.calls:
        if call.resolved_target:
            reverse_calls[call.resolved_target].add(
                f"{call.source_file}:{call.line} ({call.source_symbol})"
            )
        else:
            unresolved.append({
                "file": call.source_file,
                "line": call.line,
                "target_name": call.target_name,
            })

    direct = set()
    for file_path in matched_files:
        direct.update(reverse_imports.get(file_path, set()))
    for symbol in matched_symbols:
        direct.update(reverse_calls.get(symbol, set()))

    visited = set(direct)
    frontier = deque((item, 1) for item in direct)
    transitive = set()
    while frontier:
        current, depth = frontier.popleft()
        if depth >= max_depth:
            continue
        # Import edges are file-based; caller locations are evidence labels.
        source_file = current.split(":", 1)[0]
        for parent in reverse_imports.get(source_file, set()):
            if parent not in visited:
                visited.add(parent)
                transitive.add(parent)
                frontier.append((parent, depth + 1))

    return {
        "target": target,
        "matched_files": sorted(matched_files),
        "matched_symbols": sorted(matched_symbols),
        "directly_affected": sorted(direct),
        "transitively_affected": sorted(transitive - direct),
        "unresolved_calls": unresolved[:100],
        "message": (
            "Static estimates only. Dynamic dispatch, reflection, runtime imports, "
            "dependency injection, and ambiguous calls may not be represented."
        ),
    }


def format_impact_report(result: dict) -> str:
    lines = [f"CHANGE IMPACT ANALYSIS: {result['target']}"]
    lines.append(f"Matched files: {', '.join(result['matched_files']) or 'none'}")
    lines.append(f"Matched symbols: {', '.join(result['matched_symbols']) or 'none'}")
    lines.append("Directly affected:")
    lines.extend(f"- {item}" for item in result["directly_affected"][:100])
    lines.append("Transitively affected:")
    lines.extend(f"- {item}" for item in result["transitively_affected"][:100])
    lines.append(f"Unresolved calls recorded: {len(result['unresolved_calls'])}")
    lines.append(result["message"])
    return "\n".join(lines)
