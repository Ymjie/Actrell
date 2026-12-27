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
    "start": contract({"name": OPTIONAL, "inputs": OBJECT, "version": OPTIONAL,
                       "definition_id": OPTIONAL, "check": FLAG, "trial": FLAG}),
    "read": contract({"view_id": OPTIONAL, "name": OPTIONAL, "instance_id": OPTIONAL, "ref": OPTIONAL,
                      "query": OPTIONAL, "version": OPTIONAL, "against": {**OBJECT, "fields": {"name": TEXT, "version": OPTIONAL}},
                      "since": REVISION, "offset": REVISION,
                      "limit": {"type": "integer", "minimum": 1, "maximum": 200, "required": False}}),
    "act": contract({"view_id": TEXT, "full": FLAG, "action": TEXT, "values": OBJECT,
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
    arguments = validate(TOOLS[command], params, key="arguments")
    result = getattr(runtime, command)(**arguments)
    if command in ("start", "read") and "name" not in arguments:
        result.pop("definition_id", None)
    return result


def call_tool(name, arguments, *, project=".", profile="default"):
    try:
        if not isinstance(name, str) or not name.startswith("actrell_"):
            raise InvalidRequest("unknown tool", field="name")
        if not isinstance(arguments, dict):
            raise InvalidRequest("expected an object", field="arguments")
        return invoke(Runtime(project, profile=profile), name.removeprefix("actrell_"), arguments)
    except (ValueError, OSError, ImportError) as error:
        return failure(error)
