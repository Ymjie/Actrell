"""Common, intentionally sparse architecture definition."""

from .kernel.contracts import contract, parse
from .kernel.errors import InvalidRequest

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
    if not definition["goal"].strip() or definition["gaps"]:
        raise InvalidRequest("完善目标和未落实的要求", field="goal" if not definition["goal"].strip() else "gaps")
    for index, quote in enumerate(definition["basis"]):
        if not quote.strip() or quote not in original:
            raise InvalidRequest("请逐字引用原文", field=f"basis[{index}]", code="definition.basis")
    for name in ("inputs", "finish"):
        if name in definition:
            definition[name] = contract(definition[name])
    if "team" in definition:
        if "finish" in definition:
            raise InvalidRequest("团队交付条件请写入 team.completion", field="finish")
        from .team.definition import extract as team_definition
        definition["team"] = team_definition(definition["team"], definition["inputs"])
    return definition
