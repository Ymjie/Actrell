"""Render CLI help and member results without invoking a host adapter."""

from pathlib import Path

from ..kernel.projection import changes as context_changes
from .commands import field_option, render_context

PACKAGE = Path(__file__).resolve().parents[1]


def field_names(keys, params, batch):
    return ", ".join(key if params[key].get("positional") else field_option(key, params[key], batch=batch)
                     for key in keys)


def field_help(field, batch, params):
    parts = []
    if description := field.get("description"):
        parts.append(description)
    if properties := field.get("properties"):
        parts.append("JSON fields: " + ", ".join(properties))
    if field.get("choices"):
        parts.append("choices: " + ", ".join(field["choices"]))
    for rule in ("requires", "excludes"):
        if field.get(rule):
            parts.append(rule + " " + field_names(field[rule], params, batch))
    if field["repeat"]:
        parts.append("repeatable")
    if field["type"] in ("json", "object") or field.get("multiline"):
        parts.append("use - for stdin")
    if batch and field["required"]:
        parts.append("required for a single item")
    default = field.get("default")
    if default is not None and default is not False and default != []:
        parts.append(f"default: {default}")
    return ", ".join(parts)


def render_result(result, project, python, *, previous=None, brief=False):
    if "member_key" in result:
        rendered = result.copy()
        rendered["member_entry"] = [
            python, "-IBS", str(PACKAGE), "--project", str(project), "--work", result["work_id"],
            "--as", result["assignment"]["assignment_id"], "--member-key=" + rendered.pop("member_key"),
        ]
        return rendered
    # Compute deltas after rendering so changes to command examples are visible.
    return context_changes(previous, render_context(result), brief=brief)
