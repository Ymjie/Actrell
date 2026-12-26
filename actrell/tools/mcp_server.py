"""Local stdio adapter. Import the optional SDK only when this command is selected."""

import asyncio
import json
from inspect import signature
from pathlib import Path

from .. import __version__
from . import call_tool, list_tools


def serve(project):
    try:
        from mcp import stdio_server, types
        from mcp.server import Server
    except ImportError as error:
        raise ImportError(f"Install the optional mcp SDK and compatible dependencies: {error}") from error

    root = Path(project).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Expected a project directory: {root}")
    tools = [types.Tool.model_validate(item) for item in list_tools()]

    async def discover(ctx, params):
        return types.ListToolsResult(tools=tools)

    async def invoke(ctx, params):
        result = await asyncio.to_thread(call_tool, params.name, params.arguments or {}, project=root)
        text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        # Wire names work with both camelCase fields and snake_case SDK aliases.
        return types.CallToolResult.model_validate({
            "content": [{"type": "text", "text": text}],
            "structuredContent": result,
            "isError": result.get("accepted") is False,
        })

    if {"on_list_tools", "on_call_tool"} <= signature(Server).parameters.keys():
        server = Server("actrell", version=__version__, on_list_tools=discover, on_call_tool=invoke)
    else:
        server = Server("actrell", version=__version__)
        if not hasattr(server, "request_handlers") or "structuredContent" not in types.CallToolResult.model_fields:
            raise ImportError("Actrell requires MCP tool handlers and structuredContent support")

        # Older SDK decorators re-encode tool output, losing structured errors.
        async def list_request(request):
            return types.ServerResult(await discover(None, request.params))

        async def call_request(request):
            return types.ServerResult(await invoke(None, request.params))

        server.request_handlers[types.ListToolsRequest] = list_request
        server.request_handlers[types.CallToolRequest] = call_request

    async def main():
        async with stdio_server() as streams:
            await server.run(*streams, server.create_initialization_options())

    asyncio.run(main())
