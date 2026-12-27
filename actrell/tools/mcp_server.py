"""Local stdio adapter. Import the optional SDK only when this command is selected."""

import asyncio
import json
import re
from inspect import signature
from pathlib import Path

from .. import Runtime, __version__
from ..interaction.schema import object_schema
from ..kernel.errors import InvalidRequest
from ..kernel.idempotency import signature as digest
from . import call_tool, list_tools


def flow_tools(runtime, instance_id):
    """Expose only contracts that are identical across all occurrences of an action."""
    definition = runtime.read(instance_id, "definition")["detail"]
    if "flow" not in definition:
        raise InvalidRequest("静态工具展开需要声明式流程", field="instance")
    specs = {}
    for phase in definition["flow"]["states"].values():
        for name, transition in phase["actions"].items():
            fields = transition["fields"]
            if specs.setdefault(name, fields) != fields:
                specs[name] = None
    tools = {}
    for name, fields in specs.items():
        if fields is None:
            continue
        suffix = name if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name) else digest("tool", name)[:12]
        key = "actrell_do_" + suffix
        if key in tools:
            raise InvalidRequest("流程工具名称冲突", field="instance")
        purpose = definition.get("intelligence", {}).get(name, {}).get("purpose", name)
        tools[key] = (name, {"name": key, "description": f"{name} · {purpose} · {instance_id}",
                             "inputSchema": object_schema(fields)})
    return tools


class Connection:
    def __init__(self, project, instance_id=None):
        self.project = project
        self.instance_id = instance_id
        self.native = flow_tools(Runtime(project), instance_id) if instance_id else {}
        self.views = {}
        self.local = {}

    def call(self, name, arguments):
        params = dict(arguments)
        if name in self.native:
            action, _ = self.native[name]
            params = {"instance_id": self.instance_id, "action": action, "values": params}
            name = "actrell_act"
        key = params.get("instance_id")
        if name == "actrell_act" and isinstance(key, str) and isinstance(params.get("action"), str):
            prior = self.local.get((key, params["action"]), self.views.get(key))
            if prior and params["action"] != "retry":
                params.setdefault("view_id", prior)
        result = call_tool(name, params, project=self.project)
        key = result.get("instance_id")
        if key and "view_id" in result:
            ref = result.get("ref", "")
            if ref.startswith("action/"):
                self.local[key, ref[7:]] = result["view_id"]
            else:
                self.views[key] = result["view_id"]
                self.local = {k: v for k, v in self.local.items() if k[0] != key}
        return result


def serve(project, instance_id=None):
    try:
        from mcp import stdio_server, types
        from mcp.server import Server
    except ImportError as error:
        raise ImportError(f"Install the optional mcp SDK and compatible dependencies: {error}") from error

    root = Path(project).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Expected a project directory: {root}")
    connection = Connection(root, instance_id)
    expanded = [tool for _, tool in connection.native.values()]
    tools = [types.Tool.model_validate(item) for item in list_tools() + expanded]
    lock = asyncio.Lock()

    async def discover(ctx, params):
        return types.ListToolsResult(tools=tools)

    async def invoke(ctx, params):
        async with lock:
            result = await asyncio.to_thread(connection.call, params.name, params.arguments or {})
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
