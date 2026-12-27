"""Compact host views and focused rejection repairs."""

import json

from ..kernel.contracts import parse, retained_fields
from ..kernel.errors import InvalidRequest
from .forms import form
from .guidance import HINTS

COMPACT_ACTIONS = 3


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


def focus(items, compact):
    if not compact:
        return items
    result = {}
    for name, item in items.items():
        if size({**result, name: item}) > 1400:
            item = {"purpose": item["purpose"][:100], "ref": "action/" + name}
            if items[name].get("independent"):
                item["independent"] = True
            if result and size({**result, name: item}) > 1400:
                break
        result[name] = item
    return result


def forms(operations, *, compact=True, intelligence=None):
    view = {"actions": {}}
    more = []
    intelligence = intelligence or {}
    questions = focus(intelligence, compact)
    for name, fields in operations.items():
        # Always expose the question and any independence requirement with its form.
        if name in intelligence and name not in questions:
            more.append("action/" + name)
            continue
        # Leave room for decisions even when many ordinary operations precede them.
        if compact and questions and name not in questions and len(view["actions"]) >= COMPACT_ACTIONS:
            more.append("action/" + name)
            continue
        parts = form(fields, key="actions")
        candidate = {**view}
        for key, value in parts.items():
            candidate[key] = {**view.get(key, {}), name: value}
        if compact and size(candidate) > 1300:
            more.append("action/" + name)
            if name in questions:
                questions[name] = {**questions[name], "ref": "action/" + name}
        else:
            view = candidate
    if more:
        view["more"] = more
    if questions:
        view["focus"] = questions
    return view


def page(rows, offset, limit):
    values = list(rows.items())
    shown = dict(values[offset:offset + limit])
    result = {"items": shown, "total": len(values)}
    if offset + limit < len(values):
        result["next_offset"] = offset + limit
    return result
