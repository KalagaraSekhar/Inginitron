
import asyncio

try:
    from .mcp_client import list_mcp_tools, call_mcp_tool
except ImportError:
    from mcp_client import list_mcp_tools, call_mcp_tool


def discover_mcp_tools() -> list[dict]:
    """Discover MCP tools and convert them to Ollama tool definitions."""
    tools = asyncio.run(list_mcp_tools())
    ollama_tools = []

    for tool in tools:
        schema = tool.get("input_schema") or {
            "type": "object",
            "properties": {},
        }

        ollama_tools.append({
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": schema,
            },
        })

    return ollama_tools


def execute_mcp_tool(
    tool_name: str,
    arguments: dict | None = None,
) -> str:
    """Execute an MCP tool and return readable results."""
    result = asyncio.run(
        call_mcp_tool(tool_name, arguments or {})
    )

    content_parts = []

    for item in result.content:
        if hasattr(item, "text"):
            content_parts.append(item.text)

    output = "\n".join(content_parts)

    if result.is_error:
        raise RuntimeError(
            output or f"MCP tool '{tool_name}' failed."
        )

    return output or "MCP tool completed without text output."
