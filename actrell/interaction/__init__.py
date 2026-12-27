"""Compact host views and focused rejection repairs."""

import json

from ..kernel.contracts import parse, retained_fields
from ..kernel.errors import InvalidRequest
from .forms import form
from .guidance import HINTS


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def repair(error, fields, values):
    retained = retained_fields(fields, values, error)
    error.violation["parameters"].update(form(fields, retained))


def validate(fields, values):
    try:
        return parse(fields, values)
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
    if info.get("ref"):
        result["ref"] = info["ref"]
    return result


def forms(operations, *, compact=True, on_demand=()):
    view = {"actions": {}}
    more = []
    deferred = set(on_demand)
    for name, fields in operations.items():
        if name in deferred:
            more.append("action/" + name)
            continue
        parts = form(fields, key="actions")
        candidate = {**view}
        for key, value in parts.items():
            candidate[key] = {**view.get(key, {}), name: value}
        if compact and size(candidate) > 1300:
            more.append("action/" + name)
        else:
            view = candidate
    if more:
        view["more"] = more
    return view


def page(rows, offset, limit):
    values = list(rows.items())
    shown = dict(values[offset:offset + limit])
    result = {"items": shown, "total": len(values)}
    if offset + limit < len(values):
        result["next_offset"] = offset + limit
    return result
