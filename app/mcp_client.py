
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVER_SCRIPT = PROJECT_ROOT / "mcp_server" / "server.py"


async def list_mcp_tools() -> list[dict]:
    """Connect to the local MCP server and discover its tools."""
    if not SERVER_SCRIPT.is_file():
        raise FileNotFoundError(
            f"MCP server not found: {SERVER_SCRIPT}"
        )

    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
    )

    async with Client(server) as client:
        response = await client.list_tools()

        return [
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
            }
            for tool in response.tools
        ]


async def call_mcp_tool(
    tool_name: str,
    arguments: dict | None = None,
):
    """Call a discovered tool through the MCP protocol."""
    available_tools = await list_mcp_tools()

    if tool_name not in {
        tool["name"] for tool in available_tools
    }:
        raise ValueError(
            f"Unknown MCP tool: {tool_name}"
        )

    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
    )

    async with Client(server) as client:
        return await client.call_tool(
            tool_name,
            arguments or {},
        )


async def main():
    tools = await list_mcp_tools()

    print("Discovered MCP tools:")
    for tool in tools:
        print(f"- {tool['name']}: {tool['description']}")

    print("\nCalling list_project_files...")
    result = await call_mcp_tool("list_project_files")

    if result.is_error:
        raise RuntimeError("MCP tool reported an error")

    for item in result.content:
        if hasattr(item, "text"):
            print(item.text)


if __name__ == "__main__":
    asyncio.run(main())
