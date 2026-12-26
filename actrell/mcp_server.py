"""Local stdio adapter. Import the optional SDK only when this command is selected."""

import asyncio
import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import __version__
from .tools import call_tool, list_tools


def serve(project):
    try:
        if version("mcp") != "2.4.1":
            raise ImportError("MCP SDK version mismatch")
        from mcp import stdio_server, types
        from mcp.server import Server
    except (ImportError, PackageNotFoundError) as error:
        raise ImportError("Use Python 3.11+ with mcp==2.4.1 to run Actrell MCP") from error

    root = Path(project).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Expected a project directory: {root}")
    tools = [types.Tool.model_validate(item) for item in list_tools()]

    async def discover(ctx, params):
        return types.ListToolsResult(tools=tools)

    async def invoke(ctx, params):
        result = await asyncio.to_thread(call_tool, params.name, params.arguments or {}, project=root)
        text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)],
                                    structured_content=result, is_error=result.get("accepted") is False)

    server = Server("actrell", version=__version__, on_list_tools=discover, on_call_tool=invoke)

    async def main():
        async with stdio_server() as streams:
            await server.run(*streams, server.create_initialization_options())

    asyncio.run(main())
