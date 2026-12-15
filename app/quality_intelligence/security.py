from __future__ import annotations

import ast
import re
from pathlib import Path

from .common import python_files, relative, parse_python

SECRET_PATTERNS = [
    ("possible_hardcoded_secret", re.compile(
        r"(?i)\b(api[_-]?key|secret|password|token)\b\s*[:=]\s*['\"][^'\"]{8,}['\"]"
    ), "Possible hard-coded credential; verify whether the value is a real secret."),
]

TEST_PARTS = {"test", "tests", "testing", "fixtures", "fixture"}
SUBPROCESS_FUNCTIONS = {"run", "Popen", "call", "check_call", "check_output"}


def _is_test_path(file_path: str) -> bool:
    parts = Path(file_path).parts
    return any(part.lower() in TEST_PARTS or part.lower().startswith("test_") for part in parts) \
        or Path(file_path).name.startswith("test_")


def _name_of(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _input_hint(node: ast.AST) -> bool:
    """Conservative lexical hint only; this is not interprocedural taint analysis."""
    hints = ("request", "user", "input", "payload", "body", "query", "form", "param", "argv")
    return any(isinstance(child, ast.Name) and any(h in child.id.lower() for h in hints)
               for child in ast.walk(node))


def _finding(file_path: str, node: ast.AST, *, rule: str, severity: str,
             symbol: str, message: str, confidence: str, context: str,
             user_input: str = "not_established", evidence: str = "ast") -> dict:
    return {
        "rule": rule, "severity": severity, "file": file_path,
        "line": getattr(node, "lineno", 1), "symbol": symbol,
        "message": message, "confidence": confidence,
        "context": context, "user_input": user_input, "evidence": evidence,
    }


class SecurityVisitor(ast.NodeVisitor):
    """Read-only AST checks. Heuristic classifications are deliberately not proofs."""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.is_test = _is_test_path(file_path)
        self.findings: list[dict] = []

    def visit_Call(self, node: ast.Call):
        name = _name_of(node.func)
        context = "test_code" if self.is_test else "production_code"

        if name in {"eval", "exec"}:
            user_hint = _input_hint(node.args[0]) if node.args else False
            self.findings.append(_finding(
                self.file_path, node, rule="dynamic_code_execution",
                severity="high", symbol=f"{name}()",
                message="Executable dynamic-code call. Review the argument's origin and trust boundary.",
                confidence="high_pattern", context=context,
                user_input="possible_user_input_hint" if user_hint else "not_established",
            ))

        # literal_eval is inventoried as informational, never equated with eval.
        if isinstance(node.func, ast.Attribute) and name == "literal_eval":
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "ast":
                self.findings.append(_finding(
                    self.file_path, node, rule="safe_literal_parser_usage",
                    severity="info", symbol="ast.literal_eval()",
                    message="Parses Python literals; it does not execute arbitrary Python code. Bound input size and handle parsing errors if input is untrusted.",
                    confidence="ast_exact", context=context,
                    user_input="possible_user_input_hint" if (node.args and _input_hint(node.args[0])) else "not_established",
                ))

        if isinstance(node.func, ast.Attribute) and name in {"load", "loads"}:
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "pickle":
                self.findings.append(_finding(
                    self.file_path, node, rule="unsafe_deserialization",
                    severity="high", symbol=f"pickle.{name}()",
                    message="Pickle deserialization can execute code; never load untrusted pickle data.",
                    confidence="high_pattern", context=context,
                    user_input="possible_user_input_hint" if (node.args and _input_hint(node.args[0])) else "not_established",
                ))

        # Inspect subprocess APIs without treating their mere use as a vulnerability.
        is_subprocess = isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
            and node.func.value.id == "subprocess" and name in SUBPROCESS_FUNCTIONS
        if is_subprocess:
            shell_true = any(k.arg == "shell" and isinstance(k.value, ast.Constant)
                             and k.value.value is True for k in node.keywords)
            command = node.args[0] if node.args else None
            def is_safe_literal_arg(item: ast.AST) -> bool:
                return (
                    isinstance(item, ast.Constant) and isinstance(item.value, str)
                ) or (
                    isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name)
                    and item.value.id == "sys" and item.attr == "executable"
                )
            literal_sequence = isinstance(command, (ast.List, ast.Tuple)) and all(
                is_safe_literal_arg(item) for item in command.elts
            )
            dynamic_command = command is not None and not literal_sequence
            user_hint = bool(command and _input_hint(command))
            if shell_true:
                severity = "high" if user_hint else "medium"
                message = "shell=True enables shell interpretation; verify whether any command component is user-controlled."
                rule = "subprocess_shell_enabled"
                confidence = "high_pattern"
            elif dynamic_command:
                severity = "medium" if user_hint else "low"
                message = "Subprocess command is not a fully literal argument list; inspect command construction and input provenance."
                rule = "subprocess_dynamic_command"
                confidence = "heuristic"
            else:
                severity = "info"
                message = "Subprocess invocation uses a literal argument sequence; this reduces shell-injection risk but does not sandbox the executed program."
                rule = "subprocess_literal_argv"
                confidence = "ast_exact"
            self.findings.append(_finding(
                self.file_path, node, rule=rule, severity=severity,
                symbol=f"subprocess.{name}()", message=message,
                confidence=confidence, context=context,
                user_input="possible_user_input_hint" if user_hint else "not_established",
            ))

        if isinstance(node.func, ast.Attribute) and name in {"execute", "executemany"}:
            if node.args and isinstance(node.args[0], ast.BinOp):
                self.findings.append(_finding(
                    self.file_path, node, rule="possible_sql_string_concatenation",
                    severity="medium", symbol=f"{name}()",
                    message="SQL execution receives a concatenated expression; verify parameterization.",
                    confidence="heuristic", context=context,
                    user_input="possible_user_input_hint" if _input_hint(node.args[0]) else "not_established",
                ))
        self.generic_visit(node)


def _scan_string_fixtures(tree: ast.AST, file_path: str) -> list[dict]:
    """Parse code-like string literals to report examples as fixtures, not execution."""
    findings: list[dict] = []
    if not _is_test_path(file_path):
        return findings
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        value = node.value
        if len(value) > 20_000 or not re.search(r"\b(eval|exec)\s*\(", value):
            continue
        try:
            fixture_tree = ast.parse(value)
        except SyntaxError:
            continue
        for call in ast.walk(fixture_tree):
            if isinstance(call, ast.Call) and _name_of(call.func) in {"eval", "exec"}:
                findings.append({
                    "rule": "dynamic_code_execution_fixture", "severity": "info",
                    "file": file_path, "line": getattr(node, "lineno", 1),
                    "symbol": f"{_name_of(call.func)}() in string literal",
                    "message": "Code-like string fixture contains an eval/exec example; the string itself is not executed by this scanner.",
                    "confidence": "fixture_pattern", "context": "string_fixture",
                    "user_input": "not_established", "evidence": "parsed_string_literal",
                })
    return findings


def scan_security_patterns(project_root: str) -> dict:
    root, files = python_files(project_root)
    findings, errors = [], []
    for path in files:
        rel = relative(path, root)
        tree, error = parse_python(path, root)
        if error:
            errors.append(error)
            continue
        visitor = SecurityVisitor(rel)
        visitor.visit(tree)
        findings.extend(visitor.findings)
        findings.extend(_scan_string_fixtures(tree, rel))
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for rule, pattern, message in SECRET_PATTERNS:
            for match in pattern.finditer(source):
                line = source.count("\n", 0, match.start()) + 1
                findings.append({
                    "rule": rule, "severity": "high", "file": rel,
                    "line": line, "symbol": match.group(1),
                    "message": message, "confidence": "heuristic",
                    "context": "test_code" if _is_test_path(rel) else "production_code",
                    "user_input": "not_established", "evidence": "text_pattern",
                })
    findings.sort(key=lambda item: (item["file"], item["line"], item["rule"]))
    return {
        "files_analyzed": len(files), "findings": findings, "errors": errors,
        "scope": "Read-only Python AST and text-pattern scan. It classifies test code and string fixtures separately, inventories ast.literal_eval as informational, and reviews subprocess command shape. It does not perform complete taint analysis, prove exploitability, inspect runtime behavior, or guarantee absence of vulnerabilities.",
    }


def format_security_report(result: dict) -> str:
    lines = [
        "SECURITY PATTERN SCAN",
        f"Files analyzed: {result['files_analyzed']}",
        f"Findings (including informational): {len(result['findings'])}",
    ]
    for item in result["findings"][:200]:
        lines.append(
            f"- [{item['severity'].upper()}] {item['file']}:{item['line']} "
            f"{item['symbol']} — {item['rule']} "
            f"(confidence={item['confidence']}; context={item['context']}; "
            f"user_input={item['user_input']}; evidence={item['evidence']}): {item['message']}"
        )
    if result["errors"]:
        lines.append("Files that could not be analyzed:")
        lines.extend(f"- {item}" for item in result["errors"][:30])
    lines.append(result["scope"])
    return "\n".join(lines)
