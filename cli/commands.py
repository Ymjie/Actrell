"""Command names and examples derived from the registered action schemas."""

import shlex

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


def command(action, spec, params):
    args = action.split(":")
    batch = spec.get("batch")
    if batch and batch["field"] in params:
        rows = params[batch["field"]]
        if len(rows) > 1:
            return [*args, "--batch", "-", "--request-id", params["request_id"]]
        params, = rows
    for key, field in spec["params"].items():
        if key not in params:
            continue
        values = params[key] if field["repeat"] else [params[key]]
        for value in values:
            if not field.get("positional"):
                args.append(field_option(key, field, batch=bool(batch)))
            args.append(str(value))
    return args


def context_entry():
    return command("context", standard.CONTEXT.describe(), {"wait_bound": 15})


def render_context(result):
    if not (result.get("missing") or result.get("pending") or result.get("publication")):
        return result
    schemas = {"publish": standard.PUBLISH.describe()}
    rendered = result.copy()
    if missing := result.get("missing"):
        rendered["missing"] = {}
        for name, fields in missing.items():
            params = schemas.get(name, {}).get("params", {})
            rendered["missing"][name] = [params.get(key, {}).get("item_name", key) for key in fields]
    if result.get("pending"):
        rendered["retry"] = shlex.join(context_entry())
    if publication := result.get("publication"):
        rendered["publish_commands"] = [command("publish", schemas["publish"], publication)]
    return rendered
