from __future__ import annotations

import ast
from pathlib import Path

from .common import python_files, relative, parse_python, function_nodes


def analyze_test_mapping(project_root: str) -> dict:
    """Heuristically pair source modules with conventional test filenames.

    This is not runtime coverage and does not prove a test exercises a module.
    """
    root, files = python_files(project_root)
    source_files, test_files = [], []
    test_function_count = 0
    errors = []
    for path in files:
        rel = relative(path, root)
        is_test = path.name.startswith("test_") or path.name.endswith("_test.py") or "tests" in path.parts
        tree, error = parse_python(path, root)
        if error:
            errors.append(error)
            continue
        if is_test:
            test_files.append(rel)
            test_function_count += sum(
                1 for node in function_nodes(tree)
                if node.name.startswith("test_")
            )
        elif not path.name.startswith("conftest"):
            source_files.append(rel)

    test_stems = set()
    for item in test_files:
        stem = Path(item).stem
        if stem.startswith("test_"):
            test_stems.add(stem[5:])
        elif stem.endswith("_test"):
            test_stems.add(stem[:-5])

    mappings = []
    for source in source_files:
        stem = Path(source).stem
        matched = stem in test_stems
        mappings.append({
            "source_file": source,
            "matching_test_file_found": matched,
            "matching_test_files": [
                test for test in test_files
                if Path(test).stem in {f"test_{stem}", f"{stem}_test"}
            ],
            "status": "conventional_test_filename_found" if matched else "no_conventional_test_filename_found",
        })

    return {
        "source_files": len(source_files),
        "test_files": len(test_files),
        "test_functions": test_function_count,
        "mappings": mappings,
        "unmatched_source_files": [item["source_file"] for item in mappings if not item["matching_test_file_found"]],
        "errors": errors,
        "scope": "Filename-based test mapping only. This is not measured code coverage and cannot establish whether tests execute a module or cover its branches.",
    }


def format_test_mapping_report(result: dict) -> str:
    lines = [
        "TEST MAPPING ANALYSIS",
        f"Source files: {result['source_files']}",
        f"Test files: {result['test_files']}",
        f"Test functions discovered: {result['test_functions']}",
        f"Source files without a conventional matching test filename: {len(result['unmatched_source_files'])}",
    ]
    for item in result["mappings"][:150]:
        if not item["matching_test_file_found"]:
            lines.append(f"- {item['source_file']}: no conventional matching test filename found")
        else:
            lines.append(
                f"- {item['source_file']}: {', '.join(item['matching_test_files']) or 'matching stem found'}"
            )
    if result["errors"]:
        lines.append("Files that could not be analyzed:")
        lines.extend(f"- {item}" for item in result["errors"][:30])
    lines.append(result["scope"])
    return "\n".join(lines)
