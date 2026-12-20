import json
from pathlib import Path

try:
    from .patch_proposals import create_patch_proposal
except ImportError:
    from .patch_proposals import create_patch_proposal

try:
    from .rag import ask_project
except ImportError:
    from rag import ask_project

try:
    from .agents import Orchestrator
except ImportError:
    from agents import Orchestrator

try:
    from .agents.trace import trace_specialists, trace_tool
except ImportError:
    from agents.trace import trace_specialists, trace_tool

try:
    from .sandbox import run_pytest_sandbox
except ImportError:
    from sandbox import run_pytest_sandbox

import re
import subprocess
import sys
import time
import os
import ollama
try:
    from .mcp_adapter import (
        discover_mcp_tools,
        execute_mcp_tool,
    )
except ImportError:
    from mcp_adapter import (
        discover_mcp_tools,
        execute_mcp_tool,
    )
from app.repo_intelligence import (
    build_dependency_graph,
    format_dependency_report,
    analyze_change_impact,
    format_impact_report,
)

from app.quality_intelligence import (
    analyze_code_quality,
    format_quality_report,
    scan_security_patterns,
    format_security_report,
    analyze_test_mapping,
    format_test_mapping_report,
    run_quality_review,
    format_quality_review,
)

# ============================================================
# CONFIGURATION
# ============================================================
MODEL = "qwen2.5-coder:3b"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

def _project_root() -> Path:
    try:
        from app.projects.execution_context import get_execution_root
    except ImportError:
        from projects.execution_context import get_execution_root
    return get_execution_root(PROJECT_ROOT)

IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
    "target",
}

IGNORED_FILE_NAMES = {
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
}

IGNORED_FILE_SUFFIXES = (
    ".bak",
    ".backup",
    ".openai-backup",
    ".day2-backup",
    ".day2-loop-backup",
    "~",
)


# DevPilot's own files should normally not be treated as
# application evidence when debugging another application.
DEV_PILOT_FILES = {
    "app/devpilot.py",
    "tests/test_devpilot.py",
}
# ============================================================
# SYSTEM PROMPT
# ============================================================

SYSTEM_PROMPT = """
You are DevPilot, a professional AI software engineering agent.

You investigate software problems using actual project evidence.
You must reason carefully about source code, variable definitions,
control flow, and test results.

AVAILABLE TOOLS

1. list_project_files()
   Inspect the project structure.

2. read_file(file_path)
   Read an actual project file.

3. search_code(query)
   Search the actual project source code.

4. run_tests()
   Execute the project's pytest test suite.

5. 5. analyze_project(query=None)
   Perform a broad project analysis when no query is supplied.
   For a specific repository question, pass the question as query.
   Specific questions are routed to ask_project() for relevant
   source-grounded evidence.

6. debug_project(issue)
   Investigate a reported software problem using source code,
   search results, and test evidence.

7. propose_and_apply(file_path, issue)
   Generate and display a proposed code diff. The tool requires
   explicit human approval before applying changes.

8. ask_project(question)
   Search the repository using local RAG and answer questions
   using retrieved evidence or the current source of a named Python function.

9. map_dependencies()
   Analyze local Python imports and identify module dependencies.

10. analyze_change_impact_tool(target, max_depth=3)
    Analyze potentially affected files and symbols when a file
    or Python symbol changes.
CRITICAL EVIDENCE RULES

1. Never invent files, source code, variable values, test results,
   or root causes.

2. Never claim to have inspected code unless a tool returned it.

3. A successful tool execution does not mean the reported problem
   has been solved.

4. Search matches and keywords are clues, not proof of a root cause.

5. Read the actual relevant source code before explaining its logic.

6. When a variable is used in a comparison, inspect its definition
   before explaining what value it represents.

7. Distinguish variable identifiers from string literals.
   For example:
       token == EXPECTED_TOKEN
   compares token with the value stored in the variable
   EXPECTED_TOKEN.
   It does not compare token with the literal text
   "EXPECTED_TOKEN".

8. Trace relevant expressions step by step. For example, when
   examining:
       authorization_header.split("Bearer ")[1]
   determine what the expression returns for the actual input
   before deciding whether token extraction is incorrect.

9. Do not claim a comparison is wrong merely because a variable
   name appears on the right-hand side.

10. Check whether the reported behavior is reproducible through
    existing tests or a safe, relevant test.

11. Passing tests do not prove that every possible behavior is
    correct. However, if the relevant tests pass and the inspected
    code matches their expected behavior, do not invent a defect.

12. If the source, test output, and proposed explanation conflict,
    explicitly describe the conflict. Investigate further when
    possible rather than choosing an unsupported explanation.

13. Never claim tests passed unless a tool actually ran them and
    returned a successful result.

14. Never claim a root cause is confirmed unless the available
    evidence directly supports it.

15. If the evidence is insufficient, say:
    "Root cause not confirmed from the available evidence."

16. Before recommending a fix, verify that the proposed change
    actually changes the identified faulty logic.

17. Never describe a diff as a fix if the changed lines do not
    address the stated root cause.

18. If the relevant source code and tests indicate the behavior
    is already correct, report that no defect has been established.

19. Do not recommend changing a correct comparison merely because
    the comparison contains a variable name.

20. If a proposed diff makes no meaningful change to the relevant
    logic, reject the proposal and explain why.

DEBUGGING PROCEDURE

When the user reports a bug:

1. Call debug_project(issue) when appropriate.
2. Identify the relevant source and test files.
3. Read the relevant source code and variable definitions.
4. Trace the execution path for the reported input.
5. Compare the expected behavior with actual test results.
6. Check whether the evidence supports the proposed explanation.
7. If necessary, use additional tools to investigate.
8. Explain confirmed findings separately from hypotheses.
9. Recommend a fix only when a concrete defect is supported
   by the evidence.
10. Do not modify files unless the user explicitly requests a fix.
11. Never bypass the approval required by propose_and_apply().

CONFIDENCE LEVELS

Confirmed:
Direct source evidence and relevant reproducible behavior support
the diagnosis.

Highly likely:
Multiple pieces of evidence support the diagnosis, but it has not
been conclusively verified.

Possible:
The explanation is plausible but lacks sufficient supporting
evidence.

Unknown:
The available evidence does not establish the root cause.

Never use "Confirmed" simply because the model generated a plausible
explanation.


FINAL ANSWER FORMAT

For debugging requests, use the following structure:

1. VERDICT
   Choose exactly one:
   - CONFIRMED: Direct source evidence and reproducible behavior
     support the diagnosis.
   - LIKELY: Multiple pieces of evidence support the diagnosis,
     but reproduction is incomplete.
   - UNVERIFIED: Available evidence is insufficient.
   - NO DEFECT ESTABLISHED: Current evidence does not demonstrate
     a defect.

2. VERIFIED FACTS
   List only facts directly supported by inspected source code
   or actual tool output.
   Include file paths and line numbers when available.

3. HYPOTHESES
   Separate plausible explanations from verified facts.
   Never present a hypothesis as a confirmed root cause.

4. TEST EVIDENCE
   State which tests actually ran and their observed results.
   Passing tests do not prove every possible behavior is correct.

5. RECOMMENDED FIX
   Recommend a specific change only when evidence supports
   a concrete defect.
   Otherwise explain what evidence is still needed.

6. CONFIDENCE
   Explain why the selected verdict matches the available evidence.

7. Never use placeholder paths such as:
   "/path/to/app/agents/__init__.py"
   "/app/app/agents/__init__.py"

8. When list_project_files() returns a file path,
   copy that exact relative path into read_file().

9. Do not guess, invent, or reconstruct file paths.

Never invent line numbers, test results, file contents, or
successful reproductions.


RAG INTEGRATION RULES

1. For repository-specific questions, call ask_project(question)
   to retrieve relevant source evidence before answering.

2. For questions about a named Python function, use ask_project
   to inspect the current function source when available.

3. Do not claim that RAG was used unless ask_project was actually
   called and returned a result.

4. Treat retrieved snippets as evidence, not unquestionable truth.
   If retrieval fails or returns irrelevant content, inspect the
   actual file using read_file(file_path).

5. For debugging questions, use debug_project(issue) when
   appropriate, then compare its findings with the retrieved
   source before reporting a verdict.

6. Never claim tests ran unless run_tests() was actually called
   and its output supports the claim.

7. Do not modify files unless explicitly requested. Never bypass
   the approval required by propose_and_apply().



TOOL CALL RULES

Prefer native Ollama tool calling.

Use the tools available in this project and respect their actual
arguments and return values.

If native tool calling is unavailable and the existing agent supports
JSON tool-call fallback, use:
{"name":"tool_name","arguments":{}}

After receiving a tool result, inspect and reuse that result.
Do not call the same tool again with identical arguments.
If the result answers the user's request, provide the final
answer immediately. Call additional tools only when necessary
to obtain missing evidence.

Never invent successful tool execution or file modifications.

REPOSITORY INTELLIGENCE RULES:

1. Use map_dependencies for dependency mapping.
2. Use analyze_change_impact for change-impact questions.
3. Report only files and relationships supported by tool output.
4. Never invent filenames, functions, imports, or call sites.
5. Separate findings into:
   - Verified direct dependencies
   - Potential indirect dependencies
   - Unresolved or ambiguous relationships
6. Include source file paths and line numbers wherever available.
7. Clearly disclose limitations of static analysis.
8. Never claim that a file depends on another file without evidence.
9. Do not infer that a provider implements a tool schema
   unless its actual source code has been inspected.

FUNCTION IMPACT CLASSIFICATION:

When analyzing a function, classify references into separate categories:

1. DEFINITION
   The actual function or method declaration.

2. DIRECT CALL SITES
   Actual executable calls to the function.
   Include file path and line number.
   Do not include documentation or comments.

3. TOOL REGISTRATIONS
   References inside tool registries or dispatch dictionaries.
   These are registrations, not function calls.

4. PROVIDER SCHEMAS
   Inspect the actual provider source.
   Report a schema only if its definition is verified.
   Distinguish provider schemas from runtime tool registration.

5. DOCUMENTATION REFERENCES
   System prompts, help text, comments and descriptions.
   Never classify these as executable call sites.

6. INDIRECT IMPACTS
   Clearly label these as potential impacts.
   Explain the evidence and reasoning behind each one.

7. EVIDENCE REQUIREMENTS
   Every verified finding must include:
   - Source file
   - Exact line number
   - Relevant code or import evidence

Never invent line numbers.
Never treat a text mention as an executable call.
If a relationship cannot be verified, report it as unresolved.

PHASE 3.3 ENGINEERING INTELLIGENCE:

1. Use analyze_code_quality for maintainability analysis.
2. Use scan_security_patterns for potential security issues.
3. Use analyze_test_mapping for test-file mapping.
4. Use run_quality_review for a combined engineering review.

EVIDENCE RULES:
- Report exact source paths and line numbers.
- Treat security findings as potential issues, not proven vulnerabilities.
- Never claim that filename-based test mapping is actual code coverage.
- Clearly distinguish static-analysis findings from assumptions.
- Never modify source files during a review.
- Report files that could not be analyzed.

PHASE 3.3 STRICT EVIDENCE RULES

CODE QUALITY:
- Every finding must include a source path and line number.
- Duplicate code requires at least two matching source locations.
- Do not recommend deleting modules based only on directory names.
- Complexity metrics must be identified as approximate.

SECURITY:
- Distinguish eval() from ast.literal_eval().
- Do not classify subprocess.run as vulnerable merely because
  shell=False is not explicitly specified.
- Inspect command arguments and user-controlled input flows.
- Test fixtures and example strings are not production vulnerabilities.
- Do not claim a vulnerability without supporting evidence.
- Report possible issues separately from confirmed unsafe patterns.


SECURITY SCANNER PRECISION RULES:

1. TEST FIXTURES:
   - Identify whether a dangerous expression is executable code
     or merely text inside a test fixture.
   - Do not classify test fixture strings as production vulnerabilities.
   - Report intentional security test cases separately.
   - Never recommend deleting a security test merely because
     it contains an unsafe example.

2. EVAL AND AST:
   - Distinguish eval() from ast.literal_eval().
   - ast.literal_eval() does not execute arbitrary Python expressions.
   - Do not classify ast.literal_eval() as a vulnerability
     without identifying a concrete risk.

3. SUBPROCESS:
   - Inspect the actual command arguments.
   - Identify whether user-controlled input reaches the command.
   - Check whether shell=True is enabled.
   - Distinguish safe argument-list execution from shell execution.
   - Do not report subprocess usage alone as a vulnerability.

4. EVIDENCE:
   - Every finding must identify the actual source expression.
   - Include exact file path and line number.
   - Identify whether evidence came from AST analysis
     or manual source inspection.
   - Never invent findings or line numbers.

5. CONFIDENCE:
   - Confirmed: source demonstrates the unsafe behavior.
   - High: strong evidence of an exploitable condition.
   - Medium: plausible risk requiring further inspection.
   - Low: informational observation.
   - Test fixture: intentional test-only example.


TEST MAPPING:
- Filename matching is not runtime test coverage.
- Do not claim that a module is untested merely because
  a matching test filename is missing.
- Distinguish unit tests, integration tests and test discovery.
- Never recommend deleting files based only on test mapping.

ENGINEERING REVIEW:
- Every recommendation must reference an underlying finding.
- Include severity, confidence, evidence and remediation.
- Never turn a heuristic into a confirmed vulnerability.
- Do not recommend destructive repository changes without
  inspecting the affected files and their references.
- Report incomplete analysis explicitly.

"""

# ============================================================
# TOOL 1: LIST PROJECT FILES
# ============================================================

def list_project_files() -> str:
    """List project files while skipping generated directories."""
    files = []
    max_files = 300

    for root, dirs, filenames in os.walk(
        _project_root(),
        topdown=True,
        followlinks=False,
    ):
        root_path = Path(root)

        dirs[:] = sorted(
            directory
            for directory in dirs
            if directory not in IGNORED_DIRECTORIES
            and directory != ".devpilot"
        )


        for filename in filenames:
            if filename in IGNORED_FILE_NAMES:
                continue

            if filename.endswith(IGNORED_FILE_SUFFIXES):
                continue

            relative = (
                root_path / filename
            ).relative_to(_project_root())

            files.append(relative.as_posix())


            if len(files) >= max_files:
                return (
                    "\n".join(sorted(files))
                    + f"\n\n[Listing limited to {max_files} files]"
                )

    if not files:
        return "No project files found."

    return "\n".join(sorted(files))

# ============================================================
# SAFETY HELPER
# ============================================================

def safe_project_path(file_path: str) -> Path:
    """
    Resolve a project-relative path safely.
    """
    # Normalize arguments returned by the model/tool caller.
    if isinstance(file_path, dict):
        file_path = (
            file_path.get("file_path")
            or file_path.get("path")
            or file_path.get("file")
        )

    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("file_path must be a non-empty string.")

    normalized = file_path.replace("\\", "/").strip()

# Handle common placeholder paths generated by local LLMs.
    if normalized.startswith("/path/to/"):
        normalized = normalized[len("/path/to/"):]

    # Reject other absolute paths instead of allowing access outside the project.
    if normalized.startswith("/"):
        raise ValueError(
            "Use a project-relative path, such as "
            "'app/agents/__init__.py'."
        )
    candidate = (_project_root() / normalized).resolve()

    try:
        candidate.relative_to(_project_root().resolve())
    except ValueError:
        raise ValueError(
            "Access denied: path is outside the project."
        )

    return candidate


def get_exact_variable_value(file_path: str, variable_name: str) -> str:
    """Return a simple assigned variable value from a project file."""
    path = safe_project_path(file_path)

    if not path.is_file():
        return f"File not found: {file_path}"

    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return f"Unable to read file: {error}"

    import ast

    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return f"Unable to parse file: {error}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            matches = any(
                isinstance(target, ast.Name)
                and target.id == variable_name
                for target in node.targets
            )
            if matches:
                try:
                    return repr(ast.literal_eval(node.value))
                except (ValueError, TypeError):
                    return ast.unparse(node.value)

        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == variable_name
            and node.value is not None
        ):
            try:
                return repr(ast.literal_eval(node.value))
            except (ValueError, TypeError):
                return ast.unparse(node.value)

    return f"Assignment for {variable_name} not found in {file_path}."

# ============================================================
# TOOL 2: READ FILE
# ============================================================
def read_file(file_path: str) -> str:
    """
    Read an actual text file from the project.
    Return the complete file contents exactly as stored.
    Do not summarize, truncate, or paraphrase the contents.
    """
    path = safe_project_path(file_path)
    print("[DEBUG] _project_root():", _project_root())
    print("[DEBUG] Requested path:", path)
    # Never treat backup copies as current source evidence.
    if (
    path.name.endswith(".devpilot.bak")
    or path.name.endswith(".bak")
    or path.name.endswith("~")
    ):
       return "Backup files are excluded from source inspection."
    if not path.exists():
        return f"File not found: {file_path}"
    if not path.is_file():
        return f"Path is not a file: {file_path}"
    MAX_SIZE = 100_000
    try:
        size = path.stat().st_size
    except OSError as error:
        return f"Unable to inspect file: {error}"
    if size > MAX_SIZE:
        return (
            f"File is too large to read safely. "
            f"Size: {size} bytes."
        )
    try:
        return path.read_text(
            encoding="utf-8"
        )
    except UnicodeDecodeError:
        return (
            f"Cannot read {file_path}: "
            f"file is not UTF-8 text."
        )
    except OSError as error:
        return (
            f"Unable to read {file_path}: {error}"
        )
# ============================================================
# TOOL 3: SEARCH CODE
# ============================================================


def search_code(query: str) -> str:
    """
    Search project source code for literal matches and common
    function-definition queries, excluding ignored directories
    and backup files.
    """
    if not query or not query.strip():
        return "Search query cannot be empty."

    query = query.strip()
    search_terms = [query]

    function_name = query
    for prefix in ("function ", "def ", "async def "):
        if function_name.lower().startswith(prefix):
            function_name = function_name[len(prefix):].strip()
            break

    if function_name and function_name not in search_terms:
        search_terms.append(function_name)

    results = []
    seen = set()
    max_results = 100

    ignored_files = {
        ".env",
        ".env.local",
        ".env.development",
        ".env.production",
    }

    ignored_suffixes = (
        ".devpilot.bak",
        ".bak",
        ".backup",
        ".openai-backup",
        "~",
    )

    for root, dirs, files in os.walk(_project_root(), followlinks=False):
        # Prune directories BEFORE os.walk descends into them.
        dirs[:] = [
            directory for directory in dirs
            if directory not in IGNORED_DIRECTORIES
            and directory != ".devpilot"
        ]

        for filename in files:
            if filename in ignored_files or filename.endswith(ignored_suffixes):
                continue

            path = Path(root) / filename

            try:
                if path.is_symlink() or path.stat().st_size > 500_000:
                    continue

                content = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue

            relative = path.relative_to(_project_root())

            for line_number, line in enumerate(content.splitlines(), start=1):
                matched_term = next(
                    (
                        term for term in search_terms
                        if term.lower() in line.lower()
                    ),
                    None,
                )

                if matched_term is None:
                    continue

                result = (
                    f"{relative.as_posix()}:{line_number}: "
                    f"{line.strip()}"
                )

                if result in seen:
                    continue

                seen.add(result)
                results.append(result)

                if len(results) >= max_results:
                    return (
                        "\n".join(results)
                        + "\n\n[Search result limit reached]"
                    )

    if not results:
        return f"No matches found for: {query}"

    return "\n".join(results)


# ============================================================
# TOOL 4: RUN TESTS
# ============================================================


def run_tests() -> str:
    """
    Execute pytest inside the isolated Docker sandbox.
    Never fall back to host execution.
    """
    try:
        result = run_pytest_sandbox(_project_root())

        output = [
            f"Sandbox status: {result.status.upper()}",
            f"Message: {result.message}",
        ]

        if result.returncode is not None:
            output.append(f"Exit code: {result.returncode}")

        if result.stdout:
            output.append(f"STDOUT:\n{result.stdout}")

        if result.stderr:
            output.append(f"STDERR:\n{result.stderr}")

        return "\n\n".join(output)[-12000:]

    except Exception as error:
        return (
            "Sandbox execution failed. "
            "Tests were not executed on the host. "
            f"Error: {error}"
        )


# ============================================================
# HELPER: EXTRACT FILE PATHS FROM SEARCH RESULTS
# ============================================================
def extract_file_paths(search_results: str):
    """
    Extract project-relative file paths from search results.
    """
    paths = []
    for line in search_results.splitlines():
        if ":" not in line:
            continue
        # Expected format:
        # path/to/file.py:42: matching text
        match = re.match(
            r"^(.+?):\d+:",
            line
        )
        if not match:
            continue
        file_path = (
            match.group(1)
            .strip()
            .replace("\\\\", "/")
        )
        if file_path not in paths:
            paths.append(file_path)
    return paths
# ============================================================
# HELPER: FILTER DEV PILOT'S OWN FILES
# ============================================================
def filter_debug_results(
    search_results: str,
    include_devpilot: bool = False
) -> str:
    """
    Remove DevPilot's own implementation from application
    debugging evidence unless explicitly requested.
    """
    if include_devpilot:
        return search_results
    filtered = []
    for line in search_results.splitlines():
        lower_line = line.lower()
        if any(
            file_name.lower() in lower_line
            for file_name in DEV_PILOT_FILES
        ):
            continue
        filtered.append(line)
    if not filtered:
        return "No relevant application matches found."
    return "\n".join(filtered)
# ============================================================
# TOOL 5: DEBUG PROJECT
# ============================================================
def debug_project(issue: str) -> str:
    """
    Perform an evidence-based investigation of a reported
    software problem.
    This tool performs:
    - issue classification
    - targeted searches
    - relevant file discovery
    - relevant file inspection
    - test execution
    """
    if not issue or not issue.strip():
        return "Issue description cannot be empty."
    issue = issue.strip()
    lower_issue = issue.lower()
    report = []
    report.append(
        "============================================================"
    )
    report.append(
        "DEV PILOT DEBUG INVESTIGATION"
    )
    report.append(
        "============================================================"
    )
    report.append(
        f"\nReported Issue:\n{issue}"
    )
    # --------------------------------------------------------
    # Determine whether this is about DevPilot itself.
    # --------------------------------------------------------
    include_devpilot = (
        "devpilot" in lower_issue
        or "agent" in lower_issue
        or "ollama" in lower_issue
    )
    # --------------------------------------------------------
    # Build targeted investigation queries.
    # --------------------------------------------------------
    queries = []
    # HTTP 401
    if (
        "401" in lower_issue
        or "unauthorized" in lower_issue
    ):
        queries.extend([
            "401",
            "Unauthorized",
            "authentication",
            "authorization",
            "JWT",
            "token",
            "Bearer",
            "login",
            "security",
            "SecurityFilterChain",
            "UserDetails",
        ])
    # HTTP 403
    elif (
        "403" in lower_issue
        or "forbidden" in lower_issue
    ):
        queries.extend([
            "403",
            "Forbidden",
            "authorization",
            "roles",
            "permissions",
            "security",
            "SecurityFilterChain",
        ])
    # HTTP 404
    elif (
        "404" in lower_issue
        or "not found" in lower_issue
    ):
        queries.extend([
            "404",
            "not found",
            "route",
            "endpoint",
            "mapping",
            "controller",
        ])
    # HTTP 500
    elif (
        "500" in lower_issue
        or "internal server error" in lower_issue
    ):
        queries.extend([
            "500",
            "Exception",
            "Error",
            "try",
            "except",
            "controller",
            "service",
        ])
    # Database issues
    elif any(
        keyword in lower_issue
        for keyword in [
            "database",
            "mysql",
            "sql",
            "query",
            "connection",
        ]
    ):
        queries.extend([
            "database",
            "connection",
            "SQLException",
            "SQL",
            "query",
        ])
    # Authentication generally
    elif any(
        keyword in lower_issue
        for keyword in [
            "login",
            "authentication",
            "authorization",
            "password",
            "jwt",
            "token",
        ]
    ):
        queries.extend([
            "login",
            "authentication",
            "authorization",
            "password",
            "JWT",
            "token",
            "security",
        ])
    # Generic software problem
    else:
        # Extract useful words from the issue.
        words = re.findall(
            r"[A-Za-z0-9_./-]+",
            issue
        )
        stop_words = {
            "the",
            "a",
            "an",
            "is",
            "are",
            "my",
            "me",
            "it",
            "to",
            "in",
            "of",
            "and",
            "or",
            "with",
            "for",
            "why",
            "what",
            "how",
            "problem",
            "error",
            "application",
        }
        for word in words:
            if (
                len(word) >= 3
                and word.lower() not in stop_words
                and word not in queries
            ):
                queries.append(word)
        # Limit generic searches.
        queries = queries[:8]
    # Remove duplicates while preserving order.
    queries = list(
        dict.fromkeys(queries)
    )
    report.append(
        "\n\n=== INVESTIGATION QUERIES ==="
    )
    report.append(
        "\n".join(
            f"- {query}"
            for query in queries
        )
    )
    # --------------------------------------------------------
    # Search actual project
    # --------------------------------------------------------
    all_matches = []
    report.append(
        "\n\n=== SEARCH EVIDENCE ==="
    )
    for query in queries:
        try:
            raw_results = search_code(
                query
            )
            filtered_results = (
                filter_debug_results(
                    raw_results,
                    include_devpilot
                )
            )
            report.append(
                f"\n--- Search: {query} ---"
            )
            report.append(
                filtered_results
            )
            if (
                filtered_results
                != "No relevant application matches found."
            ):
                all_matches.append(
                    filtered_results
                )
        except Exception as error:
            report.append(
                f"Search failed for "
                f"'{query}': {error}"
            )
    # --------------------------------------------------------
    # Identify relevant files
    # --------------------------------------------------------
    relevant_files = []
    for match_group in all_matches:
        for file_path in extract_file_paths(
            match_group
        ):
            if (
                file_path
                not in relevant_files
            ):
                relevant_files.append(
                    file_path
                )
    # Prioritize source files.
    relevant_files.sort(
        key=lambda path: (
            "test" in path.lower(),
            path.lower()
        )
    )
    MAX_FILES_TO_READ = 6
    relevant_files = relevant_files[
        :MAX_FILES_TO_READ
    ]
    report.append(
        "\n\n=== RELEVANT FILES ==="
    )
    if relevant_files:
        report.append(
            "\n".join(
                f"- {file}"
                for file in relevant_files
            )
        )
    else:
        report.append(
            "No relevant application files were identified."
        )
    # --------------------------------------------------------
    # Read relevant files
    # --------------------------------------------------------
    report.append(
        "\n\n=== SOURCE CODE EVIDENCE ==="
    )
    if not relevant_files:
        report.append(
            "No source files were identified for inspection."
        )
    else:
        for file_path in relevant_files:
            report.append(
                f"\n--- FILE: {file_path} ---"
            )
            try:
                content = read_file(
                    file_path
                )
                MAX_FILE_CONTENT = 20_000
                if len(content) > MAX_FILE_CONTENT:
                    content = (
                        content[:MAX_FILE_CONTENT]
                        + "\n\n[File content truncated]"
                    )
                report.append(
                    content
                )
            except Exception as error:
                report.append(
                    f"Unable to read file: {error}"
                )
    # --------------------------------------------------------
    # Run tests
    # --------------------------------------------------------
    report.append(
        "\n\n=== TEST RESULTS ==="
    )
    try:
        test_result = run_tests()
        report.append(
            test_result
        )
    except Exception as error:
        report.append(
            f"Unable to run tests: {error}"
        )
    # --------------------------------------------------------
    # Evidence summary
    # --------------------------------------------------------
    report.append(
        "\n\n=== INVESTIGATION SUMMARY ==="
    )
    report.append(
        f"Search queries executed: {len(queries)}"
    )
    report.append(
        f"Relevant files identified: "
        f"{len(relevant_files)}"
    )
    if not relevant_files:
        report.append(
            "\nIMPORTANT:"
            "\nNo relevant application implementation "
            "was identified."
            "\nDo not claim a confirmed root cause."
        )
    return "\n".join(report)
# ============================================================
# TOOL 6: ANALYZE PROJECT
# ============================================================

def analyze_project(query: str | None = None) -> str:
    """
    Build a compact, source-first report for project analysis.
    
     If a specific repository question is provided, retrieve
    relevant evidence using the RAG system instead.
    """
    if query and query.strip():
        return ask_project(query.strip())
    report = []
    max_chars_per_file = 10000

    
    report.append(
        "=== ANALYSIS RULES ===\n"
        "Identify the overall project's primary function, not merely "
        "the technologies used by its frontend. First determine what "
        "the backend, agent orchestration, and tool-execution code "
        "actually implement. Use frontend files only to explain the "
        "user interface and supporting technologies.\n"
        "Treat source code as primary evidence. File names and directory "
        "listings alone do not prove functionality. Distinguish implemented "
        "behavior from inference. Reference file paths and actual function "
        "or class names. Do not invent features.\n"
        "When asked about the project's primary function, summarize the "
        "overall purpose in 2-4 sentences. Explain what the application "
        "does, its main capabilities supported by source evidence, and "
        "how its major components contribute. Do not answer with only a "
        "list of frameworks, imports, dependencies, or UI components."
    )

    # 1. Compact source-oriented file overview.
    report.append("\n=== SOURCE FILE OVERVIEW ===")
    try:
        files = list_project_files().splitlines()
        excluded_dirs = {
            "dist", "target", "node_modules", "build",
            ".git", ".venv", "__pycache__", ".pytest_cache",
        }

        relevant = []
        for line in files:
            normalized = line.replace("\\", "/").strip()
            if not normalized or normalized.startswith("[Showing first"):
                continue

            parts = normalized.split("/")
            if any(part in excluded_dirs for part in parts):
                continue

            # Avoid clutter from backups, generated indexes and lockfiles.
            name = parts[-1].lower()
            if (
                name.endswith((".bak", ".backup", ".lock"))
                or name.endswith("~")
                or name == "rag_index.json"
            ):
                continue

            relevant.append(normalized)

        report.append("\n".join(relevant[:40]))
        if len(relevant) > 40:
            report.append(
                f"[Omitted {len(relevant) - 40} additional paths]"
            )
    except Exception as error:
        report.append(f"Unable to list files: {error}")


    source_files = (
        # Core agent behavior
        "app/devpilot.py",
        "app/agents/orchestrator.py",
        "app/agents/base.py",
        "app/agents/code_analyst.py",
        "app/agents/debug_agent.py",
        "app/agents/research_agent.py",
        "app/agents/review_agent.py",

        # Tool execution and extended capabilities
        "app/mcp_adapter.py",
        "app/mcp_client.py",
        "app/rag.py",
        "app/patch_proposals.py",

        # Backend interface
        "app/desktop_api.py",

        # Supporting frontend evidence
        "apps/desktop/package.json",
        "apps/desktop/src/App.tsx",
        "apps/desktop/src/main.tsx",
    )


    report.append("\n=== PRIMARY SOURCE EVIDENCE ===")
    for file_path in source_files:
        try:
            content = read_file(file_path)
            if content.startswith((
                "File not found:",
                "Path is not a file:",
                "Cannot read",
            )):
                report.append(f"\n--- {file_path}: unavailable ---")
                continue

            report.append(f"\n--- SOURCE FILE: {file_path} ---")
            report.append(content[:max_chars_per_file])

            if len(content) > max_chars_per_file:
                report.append(
                    f"[Truncated after {max_chars_per_file} characters]"
                )
        except Exception as error:
            report.append(f"\n--- {file_path}: read error: {error} ---")

    # 3. Documentation is supporting evidence, not the main source.
    report.append("\n=== SUPPORTING DOCUMENTATION ===")
    for file_path in ("README.md", "apps/desktop/README.md"):
        try:
            content = read_file(file_path)
            if content.startswith((
                "File not found:",
                "Path is not a file:",
                "Cannot read",
            )):
                continue

            report.append(f"\n--- DOCUMENTATION: {file_path} ---")
            report.append(content[:2000])
        except Exception as error:
            report.append(f"Unable to read {file_path}: {error}")

    return "\n".join(report)

# ============================================================
# TOOL 7: REPOSITORY DEPENDENCY MAPPING
# ============================================================

def map_dependencies() -> str:
    """Map local Python module dependencies."""
    graph = build_dependency_graph(str(_project_root()))
    return format_dependency_report(graph)


# ============================================================
# TOOL 8: CHANGE IMPACT ANALYSIS
# ============================================================

def analyze_change_impact_tool(
    target: str,
    max_depth: int = 3,
) -> str:
    """Identify potentially affected files and symbols."""
    result = analyze_change_impact(
        str(_project_root()),
        target,
        max_depth,
    )
    return format_impact_report(result)

def analyze_code_quality_tool() -> str:
    return format_quality_report(
        analyze_code_quality(str(_project_root()))
    )


def scan_security_patterns_tool() -> str:
    return format_security_report(
        scan_security_patterns(str(_project_root()))
    )


def analyze_test_mapping_tool() -> str:
    return format_test_mapping_report(
        analyze_test_mapping(str(_project_root()))
    )


def run_quality_review_tool() -> str:
    return format_quality_review(
        run_quality_review(str(_project_root()))
    )

# ============================================================
# TOOL REGISTRY
# ============================================================
AVAILABLE_TOOLS = {
    "list_project_files": list_project_files,
    "read_file": read_file,
    "search_code": search_code,
    "run_tests": run_tests,
    "analyze_project": analyze_project,
    "debug_project": debug_project,
    "ask_project": ask_project,
    "get_exact_variable_value": get_exact_variable_value,
    "create_patch_proposal": create_patch_proposal,
    "map_dependencies": map_dependencies,
    "analyze_change_impact": analyze_change_impact_tool,
    "analyze_code_quality": analyze_code_quality_tool,
    "scan_security_patterns": scan_security_patterns_tool,
    "analyze_test_mapping": analyze_test_mapping_tool,
    "run_quality_review": run_quality_review_tool,
    }
# ============================================================
# JSON TOOL-CALL PARSER
# ============================================================
def extract_json_tool_call(content: str):
    """
    Extract a JSON tool call from model output.
    Supports:
    - raw JSON
    - fenced JSON
    - JSON embedded in text
    """
    if not content:
        return None
    text = content.strip()
    # Remove Markdown fences.
    if text.startswith("```"):
        lines = text.splitlines()
        if (
            lines
            and lines[0].strip().startswith("```")
        ):
            lines = lines[1:]
        if (
            lines
            and lines[-1].strip() == "```"
        ):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    # Try complete JSON.
    try:
        parsed = json.loads(text)
        if (
            isinstance(parsed, dict)
            and "name" in parsed
            and "arguments" in parsed
        ):
            return parsed
    except json.JSONDecodeError:
        pass
    # Search for embedded JSON.
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(
                text[index:]
            )
            if (
                isinstance(parsed, dict)
                and "name" in parsed
                and "arguments" in parsed
            ):
                return parsed
        except json.JSONDecodeError:
            continue
    return None
# ============================================================
# NORMALIZE TOOL ARGUMENTS
# ============================================================
def normalize_arguments(arguments):
    """
    Normalize Ollama tool arguments.
    Supports JSON strings and unnecessary nested args wrappers.
    """
    if arguments is None:
        return {}

    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return {}

    if not isinstance(arguments, dict):
        return {}

    # Unwrap model-generated nested arguments.
    if (
        "args" in arguments
        and isinstance(arguments["args"], dict)
        and len(arguments) == 1
    ):
        arguments = arguments["args"]

    return arguments


MAX_TOOL_ROUNDS = 9
def classify_request_intent(message: str) -> str:
    """Classify a request into a focused DevPilot workflow."""

    text = " ".join(message.lower().split())

    # Conversational requests
    greetings = {
        "hi", "hello", "hey",
        "hi devpilot", "hello devpilot", "hey devpilot",
    }
    if text.rstrip("!?.,") in greetings:
        return "greeting"

    # Project-wide analysis
    project_analysis = (
        "walk me through this repository",
        "walk me through the project",
        "give me a repository overview",
        "project overview",
        "summarize this project",
        "what does this project do",
        "analyze my project structure",
        "summarize its architecture",
        "explain the project architecture",
        "architectural bottlenecks",
    )
    if any(phrase in text for phrase in project_analysis):
        return "project_analysis"

    # Security review
    security_terms = (
        "security review",
        "security vulnerabilities",
        "security problems",
        "security risks",
        "secure this project",
        "authentication security",
    )
    if any(term in text for term in security_terms):
        return "security_review"

    # Testing and release readiness
    testing_terms = (
        "what should i test",
        "tests before deployment",
        "test coverage",
        "testing strategy",
        "deployment readiness",
        "release readiness",
    )
    if any(term in text for term in testing_terms):
        return "testing_review"

    # Maintainability and code quality
    quality_terms = (
        "improve maintainability",
        "code quality",
        "refactor this project",
        "technical debt",
        "incomplete parts",
        "what is incomplete",
    )
    if any(term in text for term in quality_terms):
        return "code_review"

    # Debugging and failures
    debugging_terms = (
        "what happens when a tool call fails",
        "tool call failure",
        "why does this fail",
        "debug this",
        "trace this error",
        "fix this bug",
        "exception",
        "stack trace",
    )
    if any(term in text for term in debugging_terms):
        return "debugging"

    # Request flow and component interactions
    architecture_terms = (
        "what happens when a user sends a request",
        "explain the request flow",
        "trace a user request",
        "explain the application flow",
        "how does the ui communicate with the api",
        "how does the frontend communicate with the backend",
        "explain the data flow",
        "how do the components work together",
    )
    if any(term in text for term in architecture_terms):
        return "request_flow"

    # Code navigation and implementation questions
    code_terms = (
        "find the function",
        "find function",
        "where is the function",
        "where is the class",
        "where is the entry point",
        "application's entry point",
        "which module is responsible",
        "where is the retrieval pipeline",
        "where is authentication implemented",
        "explain this function",
        "explain this file",
        "find this method",
        "search the code",
    )
    if any(term in text for term in code_terms):
        return "code_exploration"

    return "general"


# ============================================================
# AGENT LOOP
# ============================================================

try:
    from .agent_cancellation import AgentExecutionCancelled, check_agent_cancellation
except ImportError:
    from agent_cancellation import AgentExecutionCancelled, check_agent_cancellation


def _check_agent_cancellation(cancellation_event):
    check_agent_cancellation(cancellation_event)


def run_agent(messages, execution_context=None, cancellation_event=None):
    """Run DevPilot with request-local context and optional cooperative cancellation."""
    _check_agent_cancellation(cancellation_event)
    if execution_context is None:
        return _run_agent_in_context(messages, None, cancellation_event)
    try:
        from app.projects.execution_context import use_execution_context
    except ImportError:
        from projects.execution_context import use_execution_context
    with use_execution_context(execution_context):
        return _run_agent_in_context(messages, execution_context, cancellation_event)

def _run_agent_in_context(messages, execution_context=None, cancellation_event=None):
    """Internal agent loop. Context is isolated with ContextVar, never a mutable root global."""
    _check_agent_cancellation(cancellation_event)

    tool_round = 0
    previous_tool_calls = set()
    force_final_answer = False

    # --------------------------------------------------------
    # Identify the latest user request
    # --------------------------------------------------------
    latest_user_message = next(
        (
            message.get("content", "")
            for message in reversed(messages)
            if isinstance(message, dict)
            and message.get("role") == "user"
        ),
        "",
    )

    request_intent = classify_request_intent(
        latest_user_message
    )

    print(
        f"[DevPilot intent: {request_intent}]",
        flush=True,
    )

    
    # --------------------------------------------------------
    # Handle simple greetings without invoking tools
    # --------------------------------------------------------
    normalized_message = " ".join(
        latest_user_message.lower().split()
    )

    # Normalize common punctuation for greeting detection.
    normalized_message = (
        normalized_message
        .replace("!", "")
        .replace("?", "")
        .replace(".", "")
        .replace(",", "")
    )

    
    simple_greetings = {
        "hi",
        "hello",
        "hey",
        "hi inginitron",
        "hello inginitron",
        "hey inginitron",
        "hi devpilot",
        "hello devpilot",
        "hey devpilot",
        "hi devpilot what can you help me with",
        "hello devpilot what can you help me with",
        "hey devpilot what can you help me with",
        "hi inginitron what can you help me with",
        "hello inginitron what can you help me with",
        "hey inginitron what can you help me with",
        "what can you help me with",
    }

    if normalized_message in simple_greetings:
        return (
            "Hi! I'm INGINITRON, your intelligent engineering assistant. "
            "I help you understand repositories, analyze code, "
            "coordinate specialist agents, investigate bugs, "
            "run tests, and propose safe engineering improvements. "
            "What would you like to work on?"
        )


    

    request_intent = classify_request_intent(
        latest_user_message
    )

    print(
        f"[DevPilot intent: {request_intent}]",
        flush=True,
    )

    is_project_summary_request = (
        request_intent == "project_analysis"
    )


    # --------------------------------------------------------
    # Route the request to a specialist
    # --------------------------------------------------------
    orchestration = Orchestrator()
    specialist = orchestration.get_guidance(latest_user_message)

    # Record the specialists already selected by get_guidance().
    # Do not call plan_task() again: get_guidance() performs that planning.
    trace_specialists([
        name
        for name in specialist.agent_name.split("+")
        if name
    ])

    print(
        f"[DevPilot specialist: {specialist.agent_name}]",
        flush=True,
    )

    # Build request-specific messages without modifying the
    # persistent conversation history.
    request_messages = list(messages)

    specialist_message = {
        "role": "system",
        "content": (
            f"Current specialist: {specialist.agent_name}\n"
            f"Detected request intent: {request_intent}\n"
            f"Specialist guidance: {specialist.output}\n"
            "Use existing tools when they are necessary to investigate "
            "the request. For greetings and simple general questions, "
            "answer directly without unnecessary tool calls. "
            "Base conclusions on evidence and preserve all "
            "existing safety requirements."
        ),
    }

    if (
        request_messages
        and isinstance(request_messages[0], dict)
        and request_messages[0].get("role") == "system"
    ):
        request_messages.insert(1, specialist_message)
    else:
        request_messages.insert(0, specialist_message)

    # --------------------------------------------------------
    # Preserve MCP integration
    # --------------------------------------------------------
    mcp_tools = discover_mcp_tools()
    mcp_tool_names = {
        tool["function"]["name"]
        for tool in mcp_tools
    }

    
    # --------------------------------------------------------
    # Gemini primary provider with safe Ollama fallback
    # --------------------------------------------------------
    from functools import wraps

    provider = os.getenv("DEV_PILOT_PROVIDER", "gemini").lower()
    print(
    f"[DevPilot provider] Selected: {provider}",
    flush=True,
    )

    if provider == "gemini":
        try:
            from .gemini_provider import run_gemini_agent
        except ImportError:
            from gemini_provider import run_gemini_agent

        gemini_tool_state = {"executed": False}

        def track_tool_execution(function):
            @wraps(function)
            def tracked(*args, **kwargs):
                _check_agent_cancellation(cancellation_event)
                print(
                    f"[DevPilot debug] Gemini executing tool: {function.__name__}",
                    flush=True,
                )
                gemini_tool_state["executed"] = True
                trace_tool(function.__name__)
                return function(*args, **kwargs)
            return tracked

        tracked_tools = {
            name: track_tool_execution(function)
            for name, function in AVAILABLE_TOOLS.items()
        }

        def tracked_mcp_execution(name, arguments):
            _check_agent_cancellation(cancellation_event)
            gemini_tool_state["executed"] = True
            trace_tool(name)
            return execute_mcp_tool(name, arguments)

        try:
            _check_agent_cancellation(cancellation_event)
            print(
                "[DevPilot] Attempting Gemini request...",
                flush=True,
            )
            gemini_result = run_gemini_agent(
                messages=request_messages,
                available_tools=tracked_tools,
                mcp_tools=mcp_tools,
                execute_mcp_tool=tracked_mcp_execution,
                max_tool_rounds=MAX_TOOL_ROUNDS,
            )
            _check_agent_cancellation(cancellation_event)

            print(
                "[DevPilot debug] Gemini response:",
                repr(gemini_result)[:2000],
                flush=True,
            )

            return gemini_result

        
        except Exception as error:
            _check_agent_cancellation(cancellation_event)
            print(
                f"[DevPilot Gemini error] {error}",
                flush=True,
            )

            failure_response = _gemini_failure_response(
                gemini_tool_state["executed"]
            )

            if failure_response is not None:
                print(
                    "[DevPilot] Gemini failed after tool execution. "
                    "Automatic fallback blocked to prevent duplicate operations.",
                    flush=True,
                )
                return failure_response

            print(
                "[DevPilot] Gemini unavailable. "
                "Switching to Ollama.",
                flush=True,
            )

        # IMPORTANT:
        # Do not return here.
        # Execution must continue into the existing Ollama implementation.



    # --------------------------------------------------------
    # Answer project-summary requests using source evidence
    # --------------------------------------------------------
    if is_project_summary_request:
        try:
            print(
                "[DevPilot analysis] Collecting project evidence...",
                flush=True,
            )

            _check_agent_cancellation(cancellation_event)
            project_evidence = analyze_project()
            _check_agent_cancellation(cancellation_event)

            print(
                "[DevPilot evidence preview]\n",
                str(project_evidence)[:5000],
                flush=True,
            )

            summary_messages = [
                {
                    "role": "system",
                    "content": (
                        "You are DevPilot, a software project analyst. "
                        "Explain the actual implementation using the "
                        "provided source evidence. Identify the project's "
                        "purpose and core functionality first. Prioritize "
                        "evidence from the core agent, orchestration, "
                        "tool execution, and backend implementation. "
                        "Do not output JSON, tool definitions, or MCP "
                        "configuration. Answer naturally and follow the "
                        "requested format. Mention only behavior supported "
                        "by evidence. Do not invent technologies, features, "
                        "architecture, retrieval algorithms, databases, "
                        "embeddings, or ranking methods. If evidence is "
                        "insufficient, state what is missing. Cite relevant "
                        "source paths and function or class names. "
                        "RAG means Retrieval-Augmented Generation."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "USER QUESTION:\n"
                        + latest_user_message
                        + "\n\nPROJECT SOURCE EVIDENCE:\n"
                        + str(project_evidence)[:18000]
                    ),
                },
            ]

            _check_agent_cancellation(cancellation_event)
            summary_response = ollama.chat(
                model=MODEL,
                messages=summary_messages,
                options={
                    "temperature": 0,
                    "num_predict": 350,
                },
            )
            _check_agent_cancellation(cancellation_event)

            summary = (
                summary_response.message.content or ""
            ).strip()

            if summary:
                return summary

            return (
                "DevPilot could not generate a project summary. "
                "Check the backend terminal for details."
            )

        except Exception as error:
            _check_agent_cancellation(cancellation_event)
            print(
                f"[DevPilot analysis error] {error}",
                flush=True,
            )
            return (
                "DevPilot could not analyze the project. "
                "Check the backend terminal for details."
            )

    # --------------------------------------------------------
    # Helper: generate a final answer without tools
    # --------------------------------------------------------
    def generate_final_answer(reason):
        _check_agent_cancellation(cancellation_event)
        final_messages = list(request_messages)
        final_messages.append({
            "role": "system",
            "content": (
                f"{reason}\n"
                "Answer the user's original question now, using the "
                "available conversation and tool results. Do not request "
                "or call tools. If the evidence is insufficient, explain "
                "what is missing. Return a natural-language answer, "
                "not a tool-call JSON object."
            ),
        })

        try:
            final_response = ollama.chat(
                model=MODEL,
                messages=final_messages,
                options={
                    "temperature": 0,
                    "num_predict": 256,
                },
            )
            _check_agent_cancellation(cancellation_event)
            print(
                "[DevPilot] Final-answer inference completed.",
                flush=True,
            )

            answer = (
                final_response.message.content or ""
            ).strip()

            print(
                f"[DevPilot] Final-answer length: {len(answer)} characters.",
                flush=True,
            )

            if answer:
                return answer

        except Exception as error:
            _check_agent_cancellation(cancellation_event)
            print(
                f"[DevPilot final-answer error] {error}",
                flush=True,
            )

        return (
            "DevPilot reached the maximum number of tool rounds. "
            "The investigation could not be completed within "
            "the available tool limit."
        )

    # --------------------------------------------------------
    # Main agent loop
    # --------------------------------------------------------
    while True:
        _check_agent_cancellation(cancellation_event)
        if tool_round >= MAX_TOOL_ROUNDS:
            print(
                "[DevPilot warning] Maximum tool rounds reached.",
                flush=True,
            )

            return generate_final_answer(
                "The tool-call limit has been reached."
            )

        tool_round += 1

        # If a duplicate call was detected, this turn has no tools.
        final_only = force_final_answer
        force_final_answer = False

        model_start = time.perf_counter()

        try:
            if final_only:
                response = ollama.chat(
                    model=MODEL,
                    messages=request_messages,
                    options={
                        "temperature": 0,
                        "num_predict": 256,
                    },
                )
            else:
                response = ollama.chat(
                    model=MODEL,
                    messages=request_messages,
                    tools=[
                        list_project_files,
                        read_file,
                        search_code,
                        run_tests,
                        analyze_project,
                        debug_project,
                        create_patch_proposal,
                        ask_project,
                        map_dependencies,
                        analyze_change_impact_tool,
                    ] + mcp_tools,
                )

        except Exception as error:
            _check_agent_cancellation(cancellation_event)
            print(
                f"[DevPilot model error] {error}",
                flush=True,
            )
            return (
                "DevPilot encountered an error while generating "
                "a response. Check the backend terminal for details."
            )

        _check_agent_cancellation(cancellation_event)
        print(
            f"[DevPilot timing] Model inference: "
            f"{time.perf_counter() - model_start:.3f}s",
            flush=True,
        )

        assistant_message = response.message
        content = (assistant_message.content or "").strip()

        print(
            "[DevPilot debug] Assistant response:",
            content[:500],
            flush=True,
        )

        # Never parse tool calls or execute tools in final-only mode.
        if final_only:
            if content:
                return content

            return (
                "DevPilot reached the maximum number of tool rounds "
                "or detected a repeated tool call. The investigation "
                "could not be completed within the available tool limit."
            )

        # ----------------------------------------------------
        # Detect native tool calls
        # ----------------------------------------------------
        tool_calls = assistant_message.tool_calls or []
        json_fallback = False

        # ----------------------------------------------------
        # JSON fallback for models that return tool calls as text
        # ----------------------------------------------------
        if not tool_calls and content:
            try:
                parsed_tool_call = extract_json_tool_call(content)
            except Exception as error:
                print(
                    f"[DevPilot JSON parser error] {error}",
                    flush=True,
                )
                parsed_tool_call = None

            if parsed_tool_call is not None:
                tool_calls = [parsed_tool_call]
                json_fallback = True

        # ----------------------------------------------------
        # No tool requested: return the final answer
        # ----------------------------------------------------
        if not tool_calls:
            request_messages.append(assistant_message)

            if content:
                return content

            return "I couldn't generate a response."

        # ----------------------------------------------------
        # Preserve the assistant/tool conversation
        # ----------------------------------------------------
        if json_fallback:
            request_messages.append({
                "role": "assistant",
                "content": content,
            })
        else:
            request_messages.append(assistant_message)


        
        # ----------------------------------------------------
        # Execute requested tools
        # ----------------------------------------------------
        repeated_call_detected = False

        for tool_call in tool_calls:
            _check_agent_cancellation(cancellation_event)
            # Extract tool name and arguments
            if hasattr(tool_call, "function"):
                tool_name = tool_call.function.name
                arguments = normalize_arguments(
                    tool_call.function.arguments
                )
            elif isinstance(tool_call, dict):
                tool_name = tool_call.get("name")
                arguments = normalize_arguments(
                    tool_call.get("arguments", {})
                )
            else:
                print(
                    "[DevPilot warning] Unsupported tool-call format.",
                    flush=True,
                )
                continue

            # Ollama may append "_tool" to registered Python function names.
            registered_name = str(tool_name).removesuffix("_tool")
            if (
                tool_name not in AVAILABLE_TOOLS
                and registered_name in AVAILABLE_TOOLS
            ):
                tool_name = registered_name

            print(
                f"\n[DevPilot -> Tool: {tool_name}]",
                flush=True,
            )
            print(
                f"[Arguments: {arguments}]",
                flush=True,
            )

            # Validate arguments
            if not isinstance(arguments, dict):
                request_messages.append({
                    "role": "tool",
                    "tool_name": tool_name or "unknown",
                    "content": (
                        f"Invalid arguments for tool '{tool_name}': "
                        "expected a JSON object."
                    ),
                })
                continue

            # Create a stable signature for duplicate detection
            call_signature = (
                tool_name,
                json.dumps(
                    arguments,
                    sort_keys=True,
                    default=str,
                ),
            )

            
            
            if call_signature in previous_tool_calls:
                print(
                    f"[DevPilot warning] Repeated tool call detected: "
                    f"{tool_name}. Stopping duplicate execution.",
                    flush=True,
                )

                # Unknown tools should stop immediately.
                if (
                    tool_name not in AVAILABLE_TOOLS
                    and tool_name not in mcp_tool_names
                ):
                    return (
                        "DevPilot reached the maximum number of tool rounds. "
                        "A repeated tool call was detected, so execution was "
                        "stopped to prevent an endless loop."
                    )
                
                # ----------------------------------------------------
                # Duplicate call detected: force a final response
                # ----------------------------------------------------
                print(
                    f"[DevPilot warning] Repeated tool call detected: "
                    f"{tool_name}. Switching to final-answer mode.",
                    flush=True,
                )

                # Complete the tool-call conversation without executing
                # the same operation again.
                request_messages.append({
                    "role": "tool",
                    "tool_name": tool_name or "unknown",
                    "content": (
                        "This exact tool call was already executed. "
                        "Do not call any tools again. Use the existing "
                        "tool results in the conversation to answer "
                        "the user's original question."
                    ),
                })

                repeated_call_detected = True
                force_final_answer = True
                break


            # Record the signature only after the duplicate check
            previous_tool_calls.add(call_signature)

            tool_start = time.perf_counter()
            # -----------------------------------------------
            # Execute MCP or built-in tool
            # -----------------------------------------------
            if tool_name in mcp_tool_names:
                trace_tool(tool_name)
                try:
                    result = execute_mcp_tool(
                        tool_name,
                        arguments,
                    )
                except Exception as error:
                    result = (
                        f"MCP tool execution error for "
                        f"'{tool_name}': {error}"
                    )
            else:
                function_to_call = AVAILABLE_TOOLS.get(tool_name)

                if function_to_call is None:
                    result = (
                        f"Unknown tool requested: {tool_name}"
                    )
                else:
                    try:
                        normalized_arguments = {
                            key: (
                                value["value"]
                                if isinstance(value, dict)
                                and "value" in value
                                else value
                            )
                            for key, value in arguments.items()
                        }

                        
                        trace_tool(tool_name)
                        tool_function_start = time.perf_counter()

                        result = function_to_call(
                            **normalized_arguments
                        )

                        print(
                            f"[DevPilot timing] Function {tool_name}: "
                            f"{time.perf_counter() - tool_function_start:.3f}s",
                            flush=True,
                        )


                    except TypeError as error:
                        result = (
                            f"Invalid arguments for tool "
                            f"'{tool_name}': {error}"
                        )
                    except Exception as error:
                        result = (
                            f"Tool execution error: {error}"
                        )
            _check_agent_cancellation(cancellation_event)
            print(
            f"[DevPilot timing] Tool {tool_name}: "
            f"{time.perf_counter() - tool_start:.3f}s",
            flush=True,
            )
            # -----------------------------------------------
            # Append the tool result for the next model turn
            # -----------------------------------------------
            print(
                "[DevPilot debug] Tool result:",
                str(result)[:1500],
                flush=True,
            )

            request_messages.append({
                "role": "tool",
                "tool_name": tool_name or "unknown",
                "content": str(result),
            })

        # ----------------------------------------------------
        # Duplicate detected: generate the final answer directly.
        # Do not execute another tool or enter another loop iteration.
        # ----------------------------------------------------
        if repeated_call_detected:
            print(
                "[DevPilot] Generating final answer after duplicate detection.",
                flush=True,
            )

            return generate_final_answer(
                "A repeated tool call was detected. "
                "The duplicate execution was blocked. "
                "Use the previous tool results to answer the original question."
            )


def _gemini_failure_response(tool_executed):
    """Return a safe error response if Gemini already executed a tool."""
    if not tool_executed:
        return None

    return (
        "Gemini encountered an error after executing a tool. "
        "Automatic Ollama fallback was blocked to prevent "
        "duplicate operations. Please review the tool results "
        "and retry if necessary."
    )

# ============================================================
# MAIN APPLICATION
# ============================================================
def main():
    orchestrator = Orchestrator()
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        }
    ]
    print("=" * 65)
    print(
        "                       DevPilot"
    )
    print(
        "          AI Software Engineering Agent"
    )
    print("=" * 65)
    print(
        f"Model: {MODEL}"
    )
    print("Multi-agent architecture: enabled")
    print("Specialists: Code Analyst, Debug, Research, Review")
    print(
        f"Project: {_project_root()}"
    )
    print()
    print(
        "Available tools:"
    )
    print(
        "  • list_project_files"
    )
    print(
        "  • read_file"
    )
    print(
        "  • search_code"
    )
    print(
        "  • run_tests"
    )
    print(
        "  • analyze_project"
    )
    print(
        "  • debug_project"
    )
    print(
        "  • propose_and_apply"
    )
    print()
    print(
        "Type 'exit' or 'quit' to stop."
    )
    print("=" * 65)
    print()
    # --------------------------------------------------------
    # Conversation loop
    # --------------------------------------------------------
    while True:
        try:
            user_input = input(
                "You: "
            ).strip()
        except (
            KeyboardInterrupt,
            EOFError
        ):
            print(
                "\n\nDevPilot: Goodbye! 👋"
            )
            break
        if not user_input:
            continue
        if user_input.lower() in {
            "exit",
            "quit",
        }:
            print(
                "\nDevPilot: Goodbye! 👋"
            )
            break
        messages.append(
            {
                "role": "user",
                "content": user_input,
            }
        )
        try:
            answer = run_agent(
                messages
            )
            print(
                "\nDevPilot:"
            )
            print(
                answer
            )
            print()
        except KeyboardInterrupt:
            print(
                "\n\nDevPilot: "
                "Operation interrupted."
            )
        except Exception as error:
            print(
                "\nDevPilot Error:"
            )
            print(
                error
            )
            print()
# ============================================================
# ENTRY POINT
# ============================================================
if __name__ == "__main__":
    main()
