"""Command names and examples derived from the registered action schemas."""

import json
import shlex

from ..architectures import ARCHITECTURES
from ..lib import standard

RESERVED = {"request-id", "check", "stage", "help"}


def field_option(key, field, *, batch=False, negative=False):
    name = field.get("item_name", key)
    if negative:
        name = field.get("negative_name", "no-" + name)
    name = name.replace("_", "-")
    if name in RESERVED or (batch and name == "batch"):
        return "--param." + name
    return "--" + name


def argument_values(field, value):
    values = value if field["repeat"] else [value]
    if field["type"] in ("json", "object"):
        return [json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in values]
    return [str(item) for item in values]


def command(action, spec, params, *, needs=()):
    args = action.split(":")
    batch = spec.get("batch")
    if batch and batch["field"] in params:
        rows = params[batch["field"]]
        if len(rows) > 1:
            return [*args, "--batch", "-", "--request-id", params["request_id"]]
        params, = rows
    for key, field in spec["params"].items():
        if key not in params and key not in needs:
            continue
        if field["type"] == "flag":
            value = params.get(key, True)
            if value != field["default"]:
                args.append(field_option(key, field, negative=not value))
            continue
        if key in params:
            values = argument_values(field, params[key])
        else:
            values = ["<" + "|".join(field.get("choices", [key])) + ">"]
        for value in values:
            if not field.get("positional"):
                args.append(field_option(key, field, batch=bool(batch)))
            args.append(value)
    return args


def context_entry():
    return command("context", standard.CONTEXT.describe(), {"wait_bound": 15})


def context_commands(result):
    architecture = result.get("architecture")
    name = architecture.get("id") if isinstance(architecture, dict) else architecture
    model = ARCHITECTURES.get(name)
    return model.commands if model else {}


def render_step(result):
    """Only a registered command has CLI syntax. Host operations pass through."""
    step = result.get("guidance", {}).get("next")
    if not step:
        return None
    action = step["action"]
    spec = context_commands(result).get(action)
    if not spec or spec.internal:
        return step
    params = step.get("params", {})
    needs = {key for key, field in spec.fields.items() if field.required or field.choices}
    needs.update(result.get("missing", {}).get(action, ()))
    targets = result.get("missing_by_target", {}).get(action, {})
    needs.update(targets.get(step.get("assignment"), ()))
    args = command(action, spec.describe(), params, needs=needs)
    return {**step, "usage": shlex.join(args)}


def render_context(result):
    step = render_step(result)
    if not (step or result.get("missing") or result.get("pending") or result.get("publication")):
        return result
    commands = context_commands(result)
    rendered = result.copy()
    if step:
        rendered["guidance"] = {**result["guidance"], "next": step}
    if missing := result.get("missing"):
        rendered["missing"] = {}
        for name, fields in missing.items():
            aliases = {key: field.item_name for key, field in commands[name].fields.items() if field.item_name}
            rendered["missing"][name] = [aliases.get(key, key) for key in fields]
    if result.get("pending"):
        rendered["retry"] = shlex.join(context_entry())
    if publication := result.get("publication"):
        rendered["publish_commands"] = [command("publish", commands["publish"].describe(), publication)]
    return rendered
