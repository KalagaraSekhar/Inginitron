import asyncio
import os
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVER_SCRIPT = PROJECT_ROOT / "mcp_server" / "server.py"


def _workspace_root() -> Path:
    # An active authenticated project context is authoritative. If its
    # workspace is unavailable, fail closed instead of falling back to the
    # application repository root.
    try:
        from app.projects.execution_context import get_execution_context
    except ImportError:
        return PROJECT_ROOT.resolve(strict=True)

    context = get_execution_context()
    if context is None:
        return PROJECT_ROOT.resolve(strict=True)

    root = Path(context.workspace_root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Selected project workspace is unavailable.")
    return root


def _server_parameters() -> StdioServerParameters:
    if not SERVER_SCRIPT.is_file():
        raise FileNotFoundError(f"MCP server not found: {SERVER_SCRIPT}")
    root = _workspace_root()
    if not root.is_dir():
        raise ValueError("Selected project workspace is unavailable.")
    inherited_keys = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PYTHONPATH", "VIRTUAL_ENV"}
    child_env = {key: value for key, value in os.environ.items() if key.upper() in inherited_keys}
    child_env["INGINITRON_WORKSPACE_ROOT"] = str(root)
    return StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
        env=child_env,
    )


async def list_mcp_tools() -> list[dict]:
    """Discover MCP tools in the current execution context."""
    async with Client(_server_parameters()) as client:
        response = await client.list_tools()
        return [
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
            }
            for tool in response.tools
        ]


async def call_mcp_tool(tool_name: str, arguments: dict | None = None):
    """Call an MCP tool using the current project's explicit workspace."""
    async with Client(_server_parameters()) as client:
        response = await client.list_tools()
        allowed = {tool.name for tool in response.tools}
        if tool_name not in allowed:
            raise ValueError(f"Unknown MCP tool: {tool_name}")
        return await client.call_tool(tool_name, arguments or {})


async def main():
    tools = await list_mcp_tools()
    print("Discovered tools:")
    for tool in tools:
        print(f"- {tool['name']}: {tool['description']}")


if __name__ == "__main__":
    asyncio.run(main())
