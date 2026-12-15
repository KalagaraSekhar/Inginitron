
"""OpenAI Responses API provider for DevPilot."""

import json
import os
from dotenv import load_dotenv
from openai import OpenAI


# Keep the same built-in tools currently exposed by the Ollama loop.
OPENAI_TOOL_NAMES = (
    "list_project_files",
    "read_file",
    "search_code",
    "run_tests",
    "analyze_project",
    "debug_project",
    "propose_and_apply",
    "ask_project",
)


def _python_tool_schema(name, function):
    """Build a Responses API function schema from a Python function."""
    import inspect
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
        "type": "function",
        "name": name,
        "description": (
            inspect.getdoc(function)
            or f"Execute the DevPilot {name} tool."
        ),
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "strict": True,
    }


def _normalize_messages(messages):
    """Convert application history to standard API messages."""
    normalized = []

    for message in messages:
        if not isinstance(message, dict):
            continue

        role = message.get("role")
        if role not in ("system", "user", "assistant"):
            continue

        content = message.get("content", "")
        if content is None:
            content = ""

        normalized.append({
            "role": role,
            "content": str(content),
        })

    return normalized


def run_openai_agent(
    messages,
    available_tools,
    mcp_tools,
    execute_mcp_tool,
    max_tool_rounds=9,
):
    """Run DevPilot with OpenAI while reusing existing tool functions."""

    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Check the project-root .env file."
        )

    client = OpenAI()
    model = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")

    tool_functions = {
        name: available_tools[name]
        for name in OPENAI_TOOL_NAMES
        if name in available_tools
    }

    schemas = [
        _python_tool_schema(name, function)
        for name, function in tool_functions.items()
    ]

    # MCP tools arrive in Ollama's {"type":"function","function":...} shape.
    mcp_names = set()

    for tool in mcp_tools:
        function_schema = tool.get("function", {})
        name = function_schema.get("name")

        if not name:
            continue

        mcp_names.add(name)
        schemas.append({
            "type": "function",
            "name": name,
            "description": function_schema.get("description", ""),
            "parameters": (
                function_schema.get("parameters")
                or {"type": "object", "properties": {}}
            ),
            "strict": False,
        })

    input_items = _normalize_messages(messages)
    previous_tool_calls = set()

    for _ in range(max_tool_rounds):
        response = client.responses.create(
            model=model,
            input=input_items,
            tools=schemas,
            tool_choice="auto",
        )

        # Preserve the model's output items for the next tool round.
        input_items.extend(response.output)

        calls = [
            item for item in response.output
            if getattr(item, "type", None) == "function_call"
        ]

        if not calls:
            return response.output_text or (
                "OpenAI returned no final text response."
            )

        for call in calls:
            tool_name = call.name

            try:
                arguments = json.loads(call.arguments or "{}")
                if not isinstance(arguments, dict):
                    raise ValueError("Tool arguments must be a JSON object.")
            except (json.JSONDecodeError, ValueError) as error:
                result = f"Invalid arguments for {tool_name}: {error}"
                input_items.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": result,
                })
                continue

            signature = (
                tool_name,
                json.dumps(arguments, sort_keys=True, default=str),
            )

            if signature in previous_tool_calls:
                result = (
                    "Repeated tool call detected. Try a different approach "
                    "using the evidence already available."
                )
            else:
                previous_tool_calls.add(signature)

                try:
                    if tool_name in mcp_names:
                        result = execute_mcp_tool(tool_name, arguments)

                    elif tool_name in tool_functions:
                        # Match the argument normalization in the Ollama path.
                        normalized = {
                            key: (
                                value["value"]
                                if isinstance(value, dict) and "value" in value
                                else value
                            )
                            for key, value in arguments.items()
                        }
                        result = tool_functions[tool_name](**normalized)

                    else:
                        result = f"Unknown tool requested: {tool_name}"

                except Exception as error:
                    # Return the error to the model without exposing a traceback.
                    result = f"Tool execution error for {tool_name}: {error}"

            input_items.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": str(result),
            })

    # One final request without tools after the tool-round limit.
    final_response = client.responses.create(
        model=model,
        input=input_items + [{
            "role": "system",
            "content": (
                "The tool-call limit has been reached. Answer now using "
                "the evidence collected. Do not request further tools. "
                "State clearly if the evidence is insufficient."
            ),
        }],
        tool_choice="none",
        max_output_tokens=500,
    )

    return final_response.output_text or (
        "DevPilot reached the maximum number of tool rounds."
    )
