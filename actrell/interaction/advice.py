"""Optional architecture-owned advice. Rules are data, never executable expressions."""

import re

from ..kernel.contracts import contract, field_paths, parse
from ..kernel.errors import InvalidRequest
from ..kernel.payload import check_payload
from ..kernel.storage import PROJECT_DIR, guidance_version
from ..kernel.values import decode
from .guidance import HINTS, core_help

TEXT = {"type": "string", "minLength": 1}
WHEN = {name: {**TEXT, "required": False} for name in ("phase", "action", "field", "code", "signal")}
GUIDANCE = contract({"rules": {"type": "object", "additionalProperties": {
    "type": "object", "fields": {
        "when": {"type": "object", "fields": WHEN, "default": {}},
        "hint": TEXT, "detail": {**TEXT, "required": False}, "example": {"required": False},
    },
}}})


def guidance_path(directory, key):
    return directory / (key + ".json")


def load_guidance(directory, key):
    path = guidance_path(directory, key)
    try:
        data = decode(path.read_text(encoding="utf-8"))
        check_payload(data, "guidance", definition=True)
        rules = parse(GUIDANCE, data)["rules"]
        for name in rules:
            if not re.fullmatch(r"[\w.-]{1,120}", name) or name in HINTS:
                raise InvalidRequest("需要独立的架构规则编号", field=name)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        return {"guidance_error": {"code": "guidance.invalid", "path": str(path), "message": str(error)}}
    return {"guidance": rules, "guidance_version": guidance_version(rules)}


def help_detail(ref, document):
    rule = ref.removeprefix("help/")
    item = document.get("guidance", {}).get(rule)
    if item is not None:
        name = document["architecture"]["name"]
        folder = "guidance"
        if name.startswith("project/"):
            folder = f".actrell/{PROJECT_DIR}/guidance/{name.removeprefix('project/')}"
        return {"owner": "architecture", "rule_id": rule, **item,
                "source": folder + "/" + document["definition_id"] + ".json",
                "guidance_version": document["guidance_version"]}
    return core_help(rule)


def _matches(when, facts, signals):
    for name, expected in when.items():
        if name == "signal":
            if expected not in signals:
                return False
        elif name == "field":
            path = facts.get(name) or ""
            if expected not in (path, re.sub(r"\[\d+\]", "[]", path)):
                return False
        elif expected != facts.get(name):
            return False
    return True


def _render(rule, item, signals):
    signal = item["when"].get("signal")
    params = signals.get(signal, {})

    def substitute(match):
        key = match[1]
        return str(params[key])[:100] if key in params else match[0]

    return {"hint": re.sub(r"\{(\w+)\}", substitute, item["hint"])[:512], "help_ref": "help/" + rule}


def suggestions(document, action, signals, fields):
    """Match only active menu entries. Code-only advice is reserved for rejection."""
    facts = {"phase": document.get("phase"), "action": action}
    paths = None
    for rule, item in document.get("guidance", {}).items():
        when = item["when"]
        if not when or "code" in when:
            continue
        if "field" in when:
            if paths is None:
                paths = {path for name, spec in fields.items() for path in field_paths(spec, name)}
            if when["field"] not in paths:
                continue
            facts["field"] = when["field"]
        if _matches(when, facts, signals):
            yield _render(rule, item, signals)


def explain(error, document, action, signals, *, repeated=False):
    """Attach advice to the same structured violation consumed by all transports."""
    info = error.violation
    details = info["parameters"]
    facts = {"phase": document.get("phase"), "action": action, "field": error.field, "code": error.code}
    rules = document.get("guidance", {})
    matches = []
    for rule, item in rules.items():
        when = item["when"]
        if rule != info["rule_id"] and not ("code" in when or "field" in when):
            continue
        if _matches(when, facts, signals):
            priority = (rule == info["rule_id"], "code" in when, len(when))
            matches.append((priority, rule, item))
    if matches:
        _, rule, item = max(matches, key=lambda match: match[0])
        advice = _render(rule, item, signals)
        if repeated:
            if "example" in item:
                advice["example"] = item["example"]
            if "detail" in item:
                advice["detail"] = item["detail"]
        if info["owner"] == "core":
            details["architecture_help"] = advice
        else:
            details.update(advice, guidance_version=document["guidance_version"])
            if info["rule_id"] == error.code:
                info["rule_id"] = rule
    elif info["owner"] == "architecture":
        details["diagnostic"] = document.get("guidance_error", {"code": "guidance.missing", "rule_id": info["rule_id"]})
    if repeated and "example" not in details and "detail" not in details:
        details["detail"] = core_help(error.code)["detail"]
