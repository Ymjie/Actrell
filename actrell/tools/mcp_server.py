"""Local stdio adapter. Import the optional SDK only when this command is selected."""

import asyncio
import json
import re
import sys
from contextlib import redirect_stdout
from importlib.metadata import version
from pathlib import Path

from .. import Runtime, __version__
from ..interaction import failure
from ..runtime.views import locate
from ..interaction.schema import object_schema
from ..kernel.errors import InvalidRequest, InvalidState
from ..kernel.idempotency import signature as digest
from . import TOOLS, call_tool, list_tools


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
        question = definition.get("intelligence", {}).get(name)
        purpose = question["purpose"] if question else name
        schema = object_schema({k: v for k, v in TOOLS["act"].items() if k != "action"})
        schema["properties"]["values"] = object_schema(fields)
        schema["required"] = ["view_id"]
        tools[key] = (name, {"name": key, "description": f"{name} · {purpose} · {instance_id}",
                             "inputSchema": schema})
    return tools


class Connection:
    def __init__(self, project, instance_id=None, *, profile="default"):
        self.project = Path(project).resolve()
        self.profile = profile
        self.instance_id = instance_id
        self.native = flow_tools(Runtime(project, profile=profile), instance_id) if instance_id else {}

    def call(self, name, arguments):
        params = dict(arguments)
        if name in self.native:
            action, _ = self.native[name]
            try:
                if "action" in params or locate(self.project, params.get("view_id")) != self.instance_id:
                    raise InvalidRequest("请使用绑定实例对应的视图和操作", field="view_id")
            except InvalidRequest as error:
                return failure(error)
            params["action"] = action
            name = "actrell_act"
        return call_tool(name, params, project=self.project, profile=self.profile)


def prepare_server(connection):
    installed = version("mcp")
    if not installed or not installed.startswith("2."):
        raise ImportError(f"Unsupported mcp version: {installed}")
    from mcp import stdio_server, types
    from mcp.server import Server

    expanded = [tool for _, tool in connection.native.values()]
    binding = json.dumps(str(connection.project), ensure_ascii=False)
    tools = []
    for item in list_tools() + expanded:
        description = f"固定项目 {binding}。{item['description']}"
        tools.append(types.Tool.model_validate({**item, "description": description}))
    listing = types.ListToolsResult(tools=tools)
    result_from_wire = types.CallToolResult.model_validate
    lock = asyncio.Lock()

    async def discover(ctx, params):
        return listing

    async def invoke(ctx, params):
        async with lock:
            result = await asyncio.to_thread(connection.call, params.name, params.arguments or {})
        text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        # Wire names work with both camelCase fields and snake_case SDK aliases.
        return result_from_wire({
            "content": [{"type": "text", "text": text}],
            "structuredContent": result,
            "isError": result.get("accepted") is False,
        })

    server = Server("actrell", version=__version__, on_list_tools=discover, on_call_tool=invoke)
    options = server.create_initialization_options()
    run = server.run
    transport = stdio_server()

    async def main():
        async with transport as streams:
            await run(*streams, options)

    return main


def serve(project, instance_id=None, *, profile="default"):
    root = Path(project).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Expected a project directory: {root}")
    # Keep startup output off the wire, then give stdio_server the real stdout.
    with redirect_stdout(sys.stderr):
        connection = Connection(root, instance_id, profile=profile)
        try:
            main = prepare_server(connection)
        except (ImportError, AttributeError, TypeError, ValueError) as error:
            raise InvalidState(f"MCP SDK 2.x 不可用，{error}", code="mcp.sdk_unavailable",
                               python=sys.executable, requirement="mcp>=2,<3",
                               hint="在独立环境安装 requirement 指定的包，将宿主命令指向该环境的 Python 并重连。"
                                    "也可用同一 ACTRELL_HOME 执行 RUN --project 项目目录 read --json '{}' 接续。") from error
    asyncio.run(main())
