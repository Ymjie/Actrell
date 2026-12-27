"""Compact host views and focused rejection repairs."""

import json

from ..kernel.contracts import parse, retained_fields
from ..kernel.errors import InvalidRequest
from .forms import compact_fields, constants, form
from .guidance import rejection


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def repair(error, fields, values, *, key="values"):
    retained = retained_fields(fields, values, error)
    error.violation["parameters"].update(form(fields, retained, key=key))


def validate(fields, values, *, key="values"):
    try:
        return parse(fields, constants(fields, values))
    except InvalidRequest as error:
        repair(error, fields, values, key=key)
        raise


def failure(error):
    info = getattr(error, "violation", {})
    result = {"error": type(error).__name__, "accepted": False, "code": info.get("code", "invalid"), "message": str(error)}
    if info.get("field"):
        result["field"] = info["field"]
    result.update(rejection(info))
    result.update(info.get("parameters", {}))
    if info.get("ref"):
        result["ref"] = info["ref"]
    return result


def forms(operations, *, compact=True, intelligence=None):
    intelligence = intelligence or {}
    cards = {}
    ordered = sorted(operations, key=lambda name: (name != "finish", name not in intelligence))
    for name in ordered:
        item = {k: v for k, v in intelligence.get(name, {}).items() if k != "references"}
        if item.get("context") == {}:
            item.pop("context")
        if operations[name]:
            item["fields"] = compact_fields(operations[name])
        # Never replace a usable form or its decision criteria with a link.
        if compact and size(item) > 900:
            item["ref"] = "action/" + name
        cards[name] = item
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
