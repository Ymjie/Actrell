"""In-process tool discovery and invocation. The project is bound by the host."""

from . import ExecutionOptions, InvalidRequest, Runtime
from .interaction import Presenter
from .interaction.schema import object_schema
from .kernel.contracts import contract, parse
from .kernel.definition import TEXT
from .kernel.values import plain

OPTIONAL_TEXT = {**TEXT, "required": False}
OBJECT = {"type": "object", "required": False}
FLAG = {"type": "boolean", "default": False}
POSITIVE = {"type": "integer", "minimum": 1, "required": False}
INSTANCE = {"instance_id": TEXT}
WRITE = {
    **INSTANCE, "request_id": OPTIONAL_TEXT, "check": FLAG,
    "expected_revision": {"type": "integer", "minimum": 0, "required": False},
}
COMPILE = {"name": TEXT, "definition": OBJECT, "version": OPTIONAL_TEXT, "model": OPTIONAL_TEXT, "check": FLAG}

# One allowlist governs both discovery and invocation, including read-only management subsets.
TOOLS = {
    "architectures": {"name": OPTIONAL_TEXT, "ref": OPTIONAL_TEXT},
    "instances": {},
    "context": {**INSTANCE, "ref": OPTIONAL_TEXT, "memory_id": OPTIONAL_TEXT,
                "offset": {"type": "integer", "minimum": 0, "default": 0}, "limit": {**POSITIVE, "maximum": 200}},
    "activate": {**COMPILE, "inputs": OBJECT, "definition_id": OPTIONAL_TEXT, "trial": FLAG},
    "advance": WRITE,
    "propose": {**WRITE, "proposal": {"type": "object"}},
    "claim": {**WRITE, "by": {**TEXT, "default": "host"}, "work_id": OPTIONAL_TEXT, "limit": POSITIVE},
    "submit": {**WRITE, "claim": TEXT, "values": OBJECT, "reason": OPTIONAL_TEXT,
               "control": {"enum": ["block", "resume", "release", "cancel"], "required": False}},
    "memory": {**WRITE, "memory_id": OPTIONAL_TEXT, "content": {"type": "string", "required": False},
               "version": POSITIVE},
    "compile": COMPILE,
    "definitions": {"name": TEXT, "ref": OPTIONAL_TEXT,
                    "diff": {"type": "array", "items": TEXT, "minItems": 2, "maxItems": 2, "required": False}},
    "trials": {},
}
CONTRACTS = {"actrell_" + name: contract(fields) for name, fields in TOOLS.items()}


def list_tools():
    """Return detached MCP-compatible descriptions, independent of any project."""
    guide = Presenter().guide
    tools = []
    for name, fields in CONTRACTS.items():
        command = name.removeprefix("actrell_")
        description = guide.text("tool." + command) if guide else command
        schema = object_schema(fields)
        if not schema["required"]:
            del schema["required"]
        tools.append({"name": name, "description": description, "inputSchema": schema})
    return plain(tools)


def _invoke(runtime, command, params):
    """Map normalized CLI or validated tool arguments to the public Python API."""
    if command == "activate":
        instance = runtime.activate(**params)
        if params.get("check"):
            return instance
        try:
            return instance.context()
        except (ValueError, OSError, ImportError) as error:
            # Creation committed before context was requested.
            return {"instance_id": instance.id, "context_error": str(error)}
    if "instance_id" not in params:
        return getattr(runtime, command)(**params)
    instance = runtime.open(params.pop("instance_id"))
    if command != "context":
        params["options"] = ExecutionOptions(request_id=params.pop("request_id", None),
                                             expected_revision=params.pop("expected_revision", None),
                                             check=params.pop("check", False))
    return getattr(instance, command)(**params)


def call_tool(name, arguments, *, project="."):
    """Return a JSON object. Domain failures carry accepted=false and repair instructions."""
    command = None
    params = {}
    try:
        if not isinstance(name, str) or name not in CONTRACTS:
            raise InvalidRequest("unknown tool", field="name")
        command = name.removeprefix("actrell_")
        if not isinstance(arguments, dict):
            raise InvalidRequest("expected a JSON object", field="arguments")
        params = parse(CONTRACTS[name], arguments)
        result = _invoke(Runtime(project), command, params.copy())
        return {command: result} if isinstance(result, list) else result
    except (ValueError, OSError, ImportError) as error:
        if hasattr(error, "feedback"):
            return error.feedback
        return Presenter().failure(error, command, instance=params.get("instance_id"), name=params.get("name"))
