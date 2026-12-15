from __future__ import annotations

import ast
from collections import defaultdict

from .common import python_files, relative, parse_python, function_nodes, complexity


def analyze_code_quality(project_root: str, long_function_lines: int = 60,
                         complexity_threshold: int = 10) -> dict:
    if not 10 <= long_function_lines <= 500:
        raise ValueError("long_function_lines must be between 10 and 500")
    if not 2 <= complexity_threshold <= 50:
        raise ValueError("complexity_threshold must be between 2 and 50")
    root, files = python_files(project_root)
    findings, errors = [], []
    normalized_bodies = defaultdict(list)
    functions_seen = 0

    for path in files:
        rel = relative(path, root)
        tree, error = parse_python(path, root)
        if error:
            errors.append(error)
            continue
        for node in function_nodes(tree):
            functions_seen += 1
            end = getattr(node, "end_lineno", node.lineno)
            length = end - node.lineno + 1
            score = complexity(node)
            qualified = node.name
            if length > long_function_lines:
                findings.append({
                    "rule": "long_function", "severity": "medium",
                    "file": rel, "line": node.lineno, "symbol": qualified,
                    "value": length, "threshold": long_function_lines,
                    "message": f"Function spans {length} lines (threshold {long_function_lines}).",
                })
            if score > complexity_threshold:
                findings.append({
                    "rule": "high_complexity", "severity": "medium",
                    "file": rel, "line": node.lineno, "symbol": qualified,
                    "value": score, "threshold": complexity_threshold,
                    "message": f"Estimated complexity is {score} (threshold {complexity_threshold}).",
                })
            # Exact AST-body matching is a candidate signal, not semantic equivalence.
            body = ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=False)
            if len(node.body) > 0:
                normalized_bodies[body].append({
                    "file": rel, "line": node.lineno, "symbol": qualified
                })

    for occurrences in normalized_bodies.values():
        distinct = {(item["file"], item["line"]) for item in occurrences}
        if len(distinct) > 1:
            for item in occurrences:
                findings.append({
                    "rule": "duplicate_function_body_candidate", "severity": "low",
                    **item, "value": len(distinct),
                    "message": "Identical normalized function AST body appears in multiple locations; review for duplication.",
                })

    findings.sort(key=lambda item: (item["file"], item["line"], item["rule"]))
    return {
        "files_analyzed": len(files), "functions_analyzed": functions_seen,
        "findings": findings, "errors": errors,
        "methodology": "Python AST heuristics; complexity is approximate and duplicate bodies are exact normalized-AST candidates.",
    }


def format_quality_report(result: dict) -> str:
    lines = [
        "CODE QUALITY ANALYSIS",
        f"Files analyzed: {result['files_analyzed']}",
        f"Functions analyzed: {result['functions_analyzed']}",
        f"Findings: {len(result['findings'])}",
    ]
    for item in result["findings"][:150]:
        lines.append(
            f"- [{item['severity'].upper()}] {item['file']}:{item['line']} "
            f"{item['symbol']} — {item['rule']}: {item['message']}"
        )
    if result["errors"]:
        lines.append("Files that could not be analyzed:")
        lines.extend(f"- {item}" for item in result["errors"][:30])
    lines.append(result["methodology"])
    return "\n".join(lines)
