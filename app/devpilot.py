import json
from pathlib import Path

try:
    from .patch_proposals import propose_and_apply
except ImportError:
    from patch_proposals import propose_and_apply

try:
    from .rag import ask_project
except ImportError:
    from rag import ask_project

try:
    from .agents import Orchestrator
except ImportError:
    from agents import Orchestrator

import re
import subprocess
import sys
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

# ============================================================
# CONFIGURATION
# ============================================================
MODEL = "qwen2.5-coder:7b"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
IGNORED_DIRECTORIES = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
}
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

5. analyze_project()
   Perform a broad project analysis.

6. debug_project(issue)
   Investigate a reported software problem using source code,
   search results, and test evidence.

7. propose_and_apply(file_path, issue)
   Generate and display a proposed code diff. The tool requires
   explicit human approval before applying changes.

8. ask_project(question)
   Search the repository using local RAG and answer questions
   using retrieved evidence or the current source of a named Python function.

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

Never invent successful tool execution or file modifications.
"""

# ============================================================
# TOOL 1: LIST PROJECT FILES
# ============================================================
def list_project_files() -> str:
    """
    List relevant files in the current software project.
    """
    files = []
    for path in PROJECT_ROOT.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(PROJECT_ROOT)
        if any(
            part in IGNORED_DIRECTORIES
            for part in relative.parts
        ):
            continue
        files.append(str(relative).replace("\\\\", "/"))
    files.sort()
    if not files:
        return "No project files found."
    MAX_FILES = 300
    if len(files) > MAX_FILES:
        return (
            "\n".join(files[:MAX_FILES])
            + f"\n\n[Showing first {MAX_FILES} "
              f"files out of {len(files)}]"
        )
    return "\n".join(files)
# ============================================================
# SAFETY HELPER
# ============================================================
def safe_project_path(file_path: str) -> Path:
    """
    Resolve a project-relative path safely.
    """
    normalized = file_path.replace("\\\\", "/")
    candidate = (
        PROJECT_ROOT / normalized
    ).resolve()
    try:
        candidate.relative_to(PROJECT_ROOT)
    except ValueError:
        raise ValueError(
            "Access denied: path is outside the project."
        )
    return candidate
# ============================================================
# TOOL 2: READ FILE
# ============================================================
def read_file(file_path: str) -> str:
    """
    Read an actual text file from the project.
    """
    path = safe_project_path(file_path)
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
    Search project source code, excluding backups and ignored directories.
    """
    if not query or not query.strip():
        return "Search query cannot be empty."

    query = query.strip()
    results = []
    max_results = 100

    for path in PROJECT_ROOT.rglob("*"):
        if not path.is_file():
            continue

        relative = path.relative_to(PROJECT_ROOT)

        if any(
            part in IGNORED_DIRECTORIES
            for part in relative.parts
        ):
            continue

        # Exclude DevPilot backups and editor backup files.
        if (
            path.name.endswith(".devpilot.bak")
            or path.name.endswith(".bak")
            or path.name.endswith("~")
        ):
            continue

        try:
            if path.stat().st_size > 500_000:
                continue
        except OSError:
            continue

        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        for line_number, line in enumerate(
            content.splitlines(), start=1
        ):
            if query.lower() in line.lower():
                results.append(
                    f"{relative.as_posix()}:{line_number}: "
                    f"{line.strip()}"
                )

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
    Execute pytest using the current Python environment.
    """
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = ""
        if result.stdout:
            output += result.stdout
        if result.stderr:
            output += (
                "\nSTDERR:\n"
                + result.stderr
            )
        if not output.strip():
            output = "pytest produced no output."
        return (
            f"Exit code: {result.returncode}\n\n"
            f"{output[-12000:]}"
        )
    except subprocess.TimeoutExpired:
        return (
            "Tests timed out after 120 seconds."
        )
    except Exception as error:
        return (
            f"Failed to run tests: {error}"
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
def analyze_project() -> str:
    """
    Perform a broad project investigation.
    """
    report = []
    report.append(
        "=== PROJECT STRUCTURE ==="
    )
    try:
        report.append(
            list_project_files()
        )
    except Exception as error:
        report.append(
            f"Unable to inspect project: {error}"
        )
    report.append(
        "\n=== CODE SEARCH ==="
    )
    for query in [
        "TODO",
        "FIXME",
        "except",
        "subprocess",
        "ollama",
    ]:
        report.append(
            f"\n--- Search: {query} ---"
        )
        try:
            report.append(
                search_code(query)
            )
        except Exception as error:
            report.append(
                f"Search failed: {error}"
            )
    report.append(
        "\n=== MAIN APPLICATION ==="
    )
    try:
        content = read_file(
            "app/devpilot.py"
        )
        if len(content) > 30_000:
            content = (
                content[:30_000]
                + "\n\n[File truncated]"
            )
        report.append(
            content
        )
    except Exception as error:
        report.append(
            f"Unable to read main application: {error}"
        )
    report.append(
        "\n=== TEST RESULTS ==="
    )
    try:
        report.append(
            run_tests()
        )
    except Exception as error:
        report.append(
            f"Unable to run tests: {error}"
        )
    return "\n".join(report)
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
    "propose_and_apply": propose_and_apply,
    "ask_project": ask_project,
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
    """
    if arguments is None:
        return {}
    if isinstance(arguments, dict):
        return arguments
    if isinstance(arguments, str):
        try:
            parsed = json.loads(
                arguments
            )
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {}
    return {}

# ============================================================
# AGENT LOOP
# ============================================================

def run_agent(messages):
    """
    Run DevPilot until a final answer is produced.
    """
    MAX_TOOL_ROUNDS = 10
    tool_round = 0

    # Identify the latest user request.
    latest_user_message = next(
        (
            message.get("content", "")
            for message in reversed(messages)
            if isinstance(message, dict)
            and message.get("role") == "user"
        ),
        "",
    )

    # Route the request to a specialist.
    orchestration = Orchestrator()
    specialist = orchestration.get_guidance(
        latest_user_message
    )

    print(
        f"[DevPilot specialist: {specialist.agent_name}]"
    )

    # Build request-specific messages without modifying the
    # persistent conversation history.
    request_messages = list(messages)

    # Add specialist guidance immediately after the original
    # system prompt, without saving it to persistent history.
    if (
        request_messages
        and isinstance(request_messages[0], dict)
        and request_messages[0].get("role") == "system"
    ):
        request_messages.insert(
            1,
            {
                "role": "system",
                "content": (
                    f"Current specialist: {specialist.agent_name}\n"
                    f"Specialist guidance: {specialist.output}\n"
                    "Use existing tools to investigate the request. "
                    "Base conclusions on evidence and preserve all "
                    "existing safety requirements."
                ),
            },
        )
    else:
        request_messages.insert(
            0,
            {
                "role": "system",
                "content": (
                    f"Current specialist: {specialist.agent_name}\n"
                    f"Specialist guidance: {specialist.output}\n"
                    "Use existing tools to investigate the request. "
                    "Base conclusions on evidence and preserve all "
                    "existing safety requirements."
                ),
            },
        )

    # Preserve existing MCP integration.
    mcp_tools = discover_mcp_tools()
    mcp_tool_names = {
        tool["function"]["name"]
        for tool in mcp_tools
    }

    while True:
        tool_round += 1
        if tool_round > MAX_TOOL_ROUNDS:
            return (
                "DevPilot stopped the investigation because "
                "the maximum number of tool rounds was reached."
            )

        # ----------------------------------------------------
        # Ask Qwen through Ollama
        # ----------------------------------------------------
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
                propose_and_apply,
                ask_project,
            ] + mcp_tools,
        )

        assistant_message = response.message
        # ----------------------------------------------------
        # Save assistant message
        # ----------------------------------------------------
        request_messages.append(
        assistant_message
        )
        # ----------------------------------------------------
        # Native Ollama tool calls
        # ----------------------------------------------------
        tool_calls = (
            assistant_message.tool_calls
        )
        # ----------------------------------------------------
        # JSON fallback
        # ----------------------------------------------------
        if not tool_calls:
            parsed_tool_call = (
                extract_json_tool_call(
                    assistant_message.content
                )
            )
            if parsed_tool_call is not None:
                tool_calls = [
                    parsed_tool_call
                ]
        # ----------------------------------------------------
        # Final answer
        # ----------------------------------------------------
        if not tool_calls:
            return assistant_message.content
        # ----------------------------------------------------
        # Execute tools
        # ----------------------------------------------------
        for tool_call in tool_calls:
            # Native Ollama call.
            if hasattr(
                tool_call,
                "function"
            ):
                tool_name = (
                    tool_call.function.name
                )
                arguments = (
                    normalize_arguments(
                        tool_call.function.arguments
                    )
                )
            # JSON fallback.
            else:
                tool_name = (
                    tool_call.get("name")
                )
                arguments = (
                    normalize_arguments(
                        tool_call.get(
                            "arguments",
                            {}
                        )
                    )
                )
            print(
                f"\n[DevPilot → Tool: {tool_name}]"
            )
            print(
                f"[Arguments: {arguments}]"
            )

            # ------------------------------------------------
            # Find and execute the requested tool
            # ------------------------------------------------
            if tool_name in mcp_tool_names:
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
                function_to_call = AVAILABLE_TOOLS.get(
                    tool_name
                )

                if function_to_call is None:
                    result = (
                        f"Unknown tool requested: "
                        f"{tool_name}"
                    )
                else:
                    try:
                        result = function_to_call(
                            **arguments
                        )
                    except TypeError as error:
                        result = (
                            f"Invalid arguments for "
                            f"tool '{tool_name}': "
                            f"{error}"
                        )
                    except Exception as error:
                        result = (
                            f"Tool execution error: "
                            f"{error}"
                        )

            print("[Tool completed]")

            # ------------------------------------------------
            # Send result back to Qwen
            # ------------------------------------------------
            request_messages.append(
                {
                    "role": "tool",
                    "tool_name": tool_name,
                    "content": str(result),
                }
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
        f"Project: {PROJECT_ROOT}"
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
