"""Render CLI help and member results without invoking a host adapter."""

from pathlib import Path

from ..capabilities import context_changes
from ..catalog.commands import render_context

PACKAGE = Path(__file__).resolve().parents[1]


def field_help(field, batch):
    parts = []
    if description := field.get("description"):
        parts.append(description)
    if properties := field.get("properties"):
        parts.append("JSON fields: " + ", ".join(properties))
    if field.get("requires"):
        parts.append("requires " + ", ".join(field["requires"]))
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
