"""Compact host views and focused rejection repairs."""

import json

from ..kernel.contracts import parse, retained_fields
from ..kernel.errors import InvalidRequest
from .forms import template


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def validate(fields, values, resolve=None):
    try:
        return parse(fields, values, resolve=resolve)
    except InvalidRequest as error:
        retained = retained_fields(fields, values, error, resolve)
        error.violation["parameters"]["template"] = template(fields, retained)
        raise


def failure(error):
    info = getattr(error, "violation", {})
    result = {"error": type(error).__name__, "accepted": False, "code": info.get("code", "invalid"), "message": str(error)}
    if info.get("field"):
        result["field"] = info["field"]
    result.update(info.get("parameters", {}))
    if info.get("ref"):
        result["ref"] = info["ref"]
    return result


def forms(operations):
    shown = {}
    for name, fields in operations.items():
        form = template(fields)
        if size({**shown, name: form}) <= 1300:
            shown[name] = form
    view = {"actions": shown}
    missing = [name for name in operations if name not in shown]
    if missing:
        view["more"] = ["action/" + name for name in missing]
    return view


def page(rows, offset, limit):
    values = list(rows.items())
    shown = dict(values[offset:offset + limit])
    result = {"items": shown, "total": len(values)}
    if offset + limit < len(values):
        result["next_offset"] = offset + limit
    return result
