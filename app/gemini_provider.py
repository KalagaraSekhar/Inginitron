
"""Gemini API provider for DevPilot."""

import inspect
import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types


BUILTIN_TOOL_NAMES = (
    "list_project_files",
    "read_file",
    "search_code",
    "run_tests",
    "analyze_project",
    "debug_project",
    "create_patch_proposal",
    "ask_project",
    "get_exact_variable_value",
    "analyze_code_quality",
    "scan_security_patterns",
    "analyze_test_mapping",
    "run_quality_review",
)


def _python_tool_schema(name, function):
    """Convert a DevPilot Python function into a Gemini declaration."""
    from typing import get_type_hints

    signature = inspect.signature(function)

    try:
        hints = get_type_hints(function)
    except Exception:
        hints = {}

    properties = {}
    required = []

    for param_name, param in signature.parameters.items():
        annotation = hints.get(param_name, param.annotation)

        if annotation is str:
            json_type = "string"
        elif annotation is int:
            json_type = "integer"
        elif annotation is float:
            json_type = "number"
        elif annotation is bool:
            json_type = "boolean"
        elif annotation is list:
            json_type = "array"
        elif annotation is dict:
            json_type = "object"
        else:
            json_type = "string"

        properties[param_name] = {"type": json_type}

        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    return {
        "type": "object",
        "properties": properties,
        "required": required,
    }


def _normalize_messages(messages):
    """Separate system instructions from Gemini conversation contents."""
    system_parts = []
    contents = []

    for message in messages:
        if not isinstance(message, dict):
            continue

        role = message.get("role")
        content = message.get("content") or ""

        if role == "system":
            system_parts.append(str(content))
        elif role in ("user", "assistant"):
            contents.append(
                types.Content(
                    role="user" if role == "user" else "model",
                    parts=[types.Part.from_text(text=str(content))],
                )
            )

    if not contents:
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text="Help with the current task.")],
            )
        )

    return "\n\n".join(system_parts), contents


def run_gemini_agent(
    messages,
    available_tools,
    mcp_tools,
    execute_mcp_tool,
    max_tool_rounds=9,
):
    """Run DevPilot with Gemini while reusing its existing tools."""

    load_dotenv(override=True)

    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_MODEL")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Add it to the backend .env file."
        )

    if not model:
        raise RuntimeError(
            "GEMINI_MODEL is missing. Set it to a model available to your API project."
        )

    tool_functions = {
        name: available_tools[name]
        for name in BUILTIN_TOOL_NAMES
        if name in available_tools
    }

    declarations = []

    for name, function in tool_functions.items():
        declarations.append(
            types.FunctionDeclaration(
                name=name,
                description=(
                    inspect.getdoc(function)
                    or f"Execute the DevPilot {name} tool."
                ),
                parameters_json_schema=_python_tool_schema(name, function),
            )
        )

    mcp_names = set()

    for tool in mcp_tools:
        function_schema = tool.get("function", {})
        name = function_schema.get("name")

        if not name or name in tool_functions or name in mcp_names:
            continue

        mcp_names.add(name)
        declarations.append(
            types.FunctionDeclaration(
                name=name,
                description=function_schema.get("description", ""),
                parameters_json_schema=(
                    function_schema.get("parameters")
                    or {"type": "object", "properties": {}}
                ),
            )
        )

    tools = (
        [types.Tool(function_declarations=declarations)]
        if declarations
        else None
    )

    system_instruction, contents = _normalize_messages(messages)
    previous_tool_calls = set()

    client = genai.Client(api_key=api_key)

    try:
        for _ in range(max_tool_rounds):
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction or None,
                    tools=tools,
                    automatic_function_calling=(
                        types.AutomaticFunctionCallingConfig(disable=True)
                    ),
                    temperature=0,
                    max_output_tokens=800,
                ),
            )

            
            candidate = (
                response.candidates[0]
                if response.candidates
                else None
            )

            model_content = (
                candidate.content
                if candidate is not None
                else None
            )

            if model_content is None:
                raise RuntimeError(
                    "Gemini returned no usable response. "
                    "Check the model's availability and API response."
                )

            function_calls = [
                part.function_call
                for part in (model_content.parts or [])
                if part.function_call and part.function_call.name
            ]

            if not function_calls:
                if response.text:
                    return response.text

                raise RuntimeError(
                    "Gemini returned no final text response."
                )

            contents.append(model_content)


            function_results = []

            for call in function_calls:
                tool_name = call.name
                arguments = call.args or {}

                if not isinstance(arguments, dict):
                    result = "Invalid tool arguments: expected a JSON object."
                else:
                    signature = (
                        tool_name,
                        json.dumps(
                            arguments,
                            sort_keys=True,
                            default=str,
                        ),
                    )

                    if signature in previous_tool_calls:
                        result = (
                            "Repeated tool call detected. Use the existing "
                            "evidence and try a different approach."
                        )
                    else:
                        previous_tool_calls.add(signature)

                        try:
                            if tool_name in mcp_names:
                                result = execute_mcp_tool(
                                    tool_name,
                                    arguments,
                                )
                            elif tool_name in tool_functions:
                                normalized = {
                                    key: (
                                        value["value"]
                                        if (
                                            isinstance(value, dict)
                                            and "value" in value
                                        )
                                        else value
                                    )
                                    for key, value in arguments.items()
                                }
                                result = tool_functions[tool_name](
                                    **normalized
                                )
                            else:
                                result = (
                                    f"Unknown tool requested: {tool_name}"
                                )
                        except Exception as error:
                            result = (
                                f"Tool execution error for {tool_name}: "
                                f"{error}"
                            )

                function_results.append(
                    types.Part.from_function_response(
                        name=tool_name,
                        response={"result": str(result)},
                    )
                )

            contents.append(
                types.Content(
                    role="user",
                    parts=function_results,
                )
            )

        # Final response after the tool-call limit; do not expose tools.
        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "The tool-call limit has been reached. Answer "
                            "using the evidence collected. Do not request "
                            "additional tools. Explain any uncertainty."
                        )
                    )
                ],
            )
        )

        final_response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction or None,
                temperature=0,
                max_output_tokens=500,
            ),
        )

        if final_response.text:
            return final_response.text

        raise RuntimeError(
            "Gemini returned no final response after the tool-call limit."
        )

    finally:
        client.close()




def generate_gemini_patch(original: str, issue: str) -> str:
    """Generate a structured, targeted patch using Gemini with bounded retries."""
    import random
    import time

    load_dotenv(override=True)

    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_MODEL")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing from the backend .env file."
        )

    if not model:
        raise RuntimeError(
            "GEMINI_MODEL is missing from the backend .env file."
        )

    from app.patch_proposals import _structured_patch_prompt

    client = genai.Client(api_key=api_key)

    retryable_statuses = {429, 500, 502, 503, 504}
    max_attempts = 4

    try:
        for attempt in range(1, max_attempts + 1):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=_structured_patch_prompt(original, issue),
                    config=types.GenerateContentConfig(
                        temperature=0,
                        max_output_tokens=8000,
                        response_mime_type="application/json",
                    ),
                )

                if not response.text or not response.text.strip():
                    raise RuntimeError(
                        "Gemini returned an empty patch proposal."
                    )

                return response.text.strip()

            except Exception as exc:
                status = (
                    getattr(exc, "code", None)
                    or getattr(exc, "status_code", None)
                )

                if status not in retryable_statuses:
                    raise

                if attempt == max_attempts:
                    raise

                delay = (2 ** (attempt - 1)) + random.uniform(0, 0.5)

                print(
                    f"Gemini temporary API error ({status}). "
                    f"Retrying in {delay:.2f}s "
                    f"(attempt {attempt}/{max_attempts})..."
                )

                time.sleep(delay)

        raise RuntimeError("Gemini patch generation exhausted all retries.")

    finally:
        client.close()

