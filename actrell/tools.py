"""The three MCP operations share the public Runtime contract with the CLI."""

from .definition import OBJECT, TEXT
from .interaction import failure, validate
from .interaction.schema import object_schema
from .kernel.contracts import contract
from .kernel.errors import InvalidRequest
from .kernel.values import plain
from .runtime import Runtime

OPTIONAL = {**TEXT, "required": False}
FLAG = {"type": "boolean", "default": False}
REVISION = {"type": "integer", "minimum": 0, "required": False}
TOOLS = {
    "start": contract({"name": OPTIONAL, "inputs": OBJECT, "definition": OBJECT, "version": OPTIONAL,
                       "definition_id": OPTIONAL, "check": FLAG, "trial": FLAG, "model": OPTIONAL}),
    "read": contract({"instance_id": OPTIONAL, "ref": OPTIONAL, "since": REVISION, "offset": REVISION,
                      "limit": {"type": "integer", "minimum": 1, "maximum": 200, "required": False}}),
    "act": contract({"instance_id": TEXT, "action": TEXT, "values": OBJECT, "request_id": OPTIONAL,
                     "expected_revision": REVISION, "check": FLAG}),
}
GUIDE = {
    "start": "传 name 看原文和输入模板，加 inputs 对象正式启动。check=true 仅预演。省略 name 列出架构。",
    "read": "传 instance_id 接续，since 查增量。ref 取回执中的引用，查可选字段用 action/当前操作名。省略编号列出实例。",
    "act": "选 actions 的键作 action，对应模板填好传给 values。finish 确认最终结果。",
}


def list_tools():
    tools = []
    for name, fields in TOOLS.items():
        schema = object_schema(fields)
        if not schema["required"]:
            del schema["required"]
        tools.append({"name": "actrell_" + name, "description": GUIDE[name], "inputSchema": schema})
    return plain(tools)


def invoke(runtime, command, params):
    if command not in TOOLS:
        raise InvalidRequest("unknown tool", field="name")
    return getattr(runtime, command)(**validate(TOOLS[command], params))


def call_tool(name, arguments, *, project="."):
    try:
        if not isinstance(name, str) or not name.startswith("actrell_"):
            raise InvalidRequest("unknown tool", field="name")
        if not isinstance(arguments, dict):
            raise InvalidRequest("expected an object", field="arguments")
        return invoke(Runtime(project), name.removeprefix("actrell_"), arguments)
    except (ValueError, OSError, ImportError) as error:
        return failure(error)
