"""The MCP operations share the public Runtime contract with the CLI."""

from ..catalog.schema import OBJECT, TEXT
from ..interaction import failure, validate
from ..interaction.guidance import GUIDE
from ..interaction.schema import object_schema
from ..kernel.contracts import contract
from ..kernel.errors import InvalidRequest
from ..kernel.values import plain
from ..runtime import Runtime

OPTIONAL = {**TEXT, "required": False}
FLAG = {"type": "boolean", "default": False}
REVISION = {"type": "integer", "minimum": 0, "required": False}
TOOLS = {
    "define": contract({"name": TEXT, "definition": {"type": "object"}, "version": OPTIONAL, "check": FLAG}),
    "start": contract({"name": OPTIONAL, "inputs": OBJECT, "definition": OBJECT, "version": OPTIONAL,
                       "definition_id": OPTIONAL, "check": FLAG, "trial": FLAG, "model": OPTIONAL, "credential": OPTIONAL}),
    "read": contract({"credential": OPTIONAL, "name": OPTIONAL, "instance_id": OPTIONAL, "ref": OPTIONAL, "since": REVISION, "offset": REVISION,
                      "limit": {"type": "integer", "minimum": 1, "maximum": 200, "required": False}}),
    "act": contract({"task_id": OPTIONAL, "credential": OPTIONAL, "instance_id": TEXT, "view_id": OPTIONAL, "full": FLAG, "action": TEXT, "values": OBJECT, "request_id": OPTIONAL,
                     "expected_revision": REVISION, "check": FLAG}),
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
    arguments = validate(TOOLS[command], params)
    result = getattr(runtime, command)(**arguments)
    if command in ("start", "read") and "name" not in arguments and "definition" not in arguments:
        result.pop("definition_id", None)
    return result


def call_tool(name, arguments, *, project="."):
    try:
        if not isinstance(name, str) or not name.startswith("actrell_"):
            raise InvalidRequest("unknown tool", field="name")
        if not isinstance(arguments, dict):
            raise InvalidRequest("expected an object", field="arguments")
        return invoke(Runtime(project), name.removeprefix("actrell_"), arguments)
    except (ValueError, OSError, ImportError) as error:
        return failure(error)
