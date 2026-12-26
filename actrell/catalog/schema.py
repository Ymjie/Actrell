"""Common, intentionally sparse architecture definition."""

from ..kernel.contracts import contract, parse
from ..kernel.errors import InvalidRequest

TEXT = {"type": "string", "minLength": 1}
STRINGS = {"type": "array", "items": TEXT, "default": []}
OBJECT = {"type": "object", "required": False}
EXTRACTION = contract({
    "goal": TEXT, "rules": STRINGS, "basis": STRINGS, "gaps": STRINGS,
    "inputs": {"type": "object", "default": {}}, "team": OBJECT,
    "records": {"type": "boolean", "default": True}, "settings": OBJECT,
    "finish": OBJECT,
})


def extract(original, data):
    definition = parse(EXTRACTION, data)
    if not definition["goal"].strip():
        raise InvalidRequest("empty goal", field="goal", code="definition.goal")
    if definition["gaps"]:
        raise InvalidRequest("unresolved requirements", field="gaps", code="definition.gaps", gaps=definition["gaps"])
    for index, quote in enumerate(definition["basis"]):
        if not quote.strip() or quote not in original:
            raise InvalidRequest("unknown source excerpt", field=f"basis[{index}]", code="definition.basis")
    for name in ("inputs", "finish"):
        if name in definition:
            definition[name] = contract(definition[name])
    if "team" in definition:
        from ..team.definition import configure
        configure(definition)
    return definition
