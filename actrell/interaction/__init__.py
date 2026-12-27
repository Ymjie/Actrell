"""Compact host views and focused rejection repairs."""

import json

from ..kernel.contracts import parse, retained_fields
from ..kernel.errors import InvalidRequest
from .forms import compact_fields, constants, form
from .guidance import HINTS


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def repair(error, fields, values):
    retained = retained_fields(fields, values, error)
    error.violation["parameters"].update(form(fields, retained))


def validate(fields, values):
    try:
        return parse(fields, constants(fields, values))
    except InvalidRequest as error:
        repair(error, fields, values)
        raise


def failure(error):
    info = getattr(error, "violation", {})
    result = {"error": type(error).__name__, "accepted": False, "code": info.get("code", "invalid"), "message": str(error)}
    if info.get("field"):
        result["field"] = info["field"]
    result.update(info.get("parameters", {}))
    if result["code"] in HINTS:
        result["hint"] = HINTS[result["code"]]
    field = result.get("field", "")
    if result["code"] == "field.unknown" and field.startswith("flow.states.") and field.endswith(".purpose"):
        result["hint"] = "流程操作只填 to 和可选 fields。把 purpose 放在 definition.intelligence.操作名 下。"
    if "latest" in result:
        result["hint"] = "核对 latest 和变化，必要时按 ref 查明细。重新判断后用 latest.view_id 提交。"
    if info.get("ref"):
        result["ref"] = info["ref"]
    return result


def forms(operations, *, compact=True, intelligence=None):
    intelligence = intelligence or {}
    cards = {}
    remaining = 2400
    ordered = sorted(operations, key=lambda name: (name != "finish", name not in intelligence))
    for name in ordered:
        spec = operations[name]
        item = {k: v for k, v in intelligence.get(name, {}).items() if k != "references"}
        if item.get("context") == {}:
            item.pop("context")
        card = {**item, "fields": compact_fields(spec)}
        large_form = compact and size(card["fields"]) > 900
        if large_form or (compact and size(card) > remaining):
            ref = "action/" + name
            card = {k: v for k, v in card.items() if k not in ("context", "guidance")}
            card["context_ref"] = ref
            if large_form or size(card) > remaining:
                card = {"ref": ref, "purpose": item.get("purpose", name)[:100]}
                if item.get("independent"):
                    card["independent"] = True
        if not card.get("fields"):
            card.pop("fields", None)
        cards[name] = card
        remaining -= size({name: card})
    return {"actions": cards}


def list_page(rows, offset, limit, key="items"):
    result = {key: rows[offset:offset + limit], "total": len(rows)}
    if offset + limit < len(rows):
        result["next_offset"] = offset + limit
    return result


def page(rows, offset, limit):
    values = list(rows.items())
    shown = dict(values[offset:offset + limit])
    result = {"items": shown, "total": len(values)}
    if offset + limit < len(values):
        result["next_offset"] = offset + limit
    return result
