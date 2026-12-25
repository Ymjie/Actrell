"""Render registered and instance-scoped request schemas as command lines."""

import argparse
import os
import sys

from .. import ExecutionOptions, Request
from ..kernel import parse_json, parse_object
from .commands import field_option
from .rendering import field_help, field_names, render_result

OPTIONS = {
    "check": "preview the request without committing",
    "request_id": "reuse this ID to retry the same request",
}


def add_options(parser, options, required=()):
    for key in options:
        if key not in OPTIONS:
            continue  # revision is global, instance identity comes from the bound schema
        help_text = OPTIONS[key]
        if key in required:
            help_text += " (required for commit)"
        parser.add_argument("--" + key.replace("_", "-"), help=help_text, default=argparse.SUPPRESS,
                            action="store_true" if key == "check" else "store")


def add_field(parser, key, params, *, batch=False):
    field = params[key]
    dest = "param:" + key
    options = {"help": field_help(field, batch, params), "default": argparse.SUPPRESS}
    required = field["required"] and not batch
    kind = field["type"]
    if field.get("positional"):
        options["metavar"] = key.upper()
        if not required:
            options["nargs"] = "?"
        name = dest
    else:
        name = field_option(key, field, batch=batch)
        options.update(dest=dest, required=required)
    if kind == "flag":
        options["action"] = "store_true"
        if field.get("default"):
            parser = parser.add_mutually_exclusive_group()
            opposite = field_option(key, field, batch=batch, negative=True)
            parser.add_argument(opposite, dest=dest, action="store_false", default=argparse.SUPPRESS)
    else:
        options["type"] = {"int": int, "number": float}.get(kind, str)
        if field.get("choices"):
            options["choices"] = field["choices"]
        elif kind in ("json", "object"):
            options["metavar"] = "JSON"
        else:
            options.setdefault("metavar", field.get("item_name", key).upper())
        if field["repeat"]:
            options["action"] = "append"
    parser.add_argument(name, **options)


def render(parser, spec):
    parser.set_defaults(schema=spec)
    add_options(parser, spec["options"], spec.get("required_options", ()))
    batch = spec.get("batch")
    if batch:
        required = ", ".join("--" + name.replace("_", "-") for name in batch["required_options"])
        parser.add_argument("--batch", choices=["-"], help=f"read a JSON array from stdin, requires {required}")
    if alternatives := spec.get("require_any"):
        parser.epilog = "Provide at least one of " + field_names(alternatives, spec["params"], bool(batch))
    if examples := spec.get("examples"):
        parser.epilog = " ".join(filter(None, [parser.epilog, "Examples:", *examples]))
    for name in spec["params"]:
        add_field(parser, name, spec["params"], batch=bool(batch))


def commands(group, schemas):
    groups = {(): group}
    for action, spec in schemas.items():
        *path, name = action.split(":")
        parent = ()
        for part in path:
            child = (*parent, part)
            if child not in groups:
                namespace = groups[parent].add_parser(part, help=f"{part} actions", allow_abbrev=False)
                groups[child] = namespace.add_subparsers(required=True, metavar="ACTION")
            parent = child
        description = spec.get("description") or f"{spec['mode']} {name.replace('-', ' ')}"
        parser = groups[parent].add_parser(name, help=description, description=description, allow_abbrev=False)
        parser.set_defaults(action_name=action)
        render(parser, spec)


def parameters(args):
    values = {key.removeprefix("param:"): value for key, value in vars(args).items() if key.startswith("param:")}
    if getattr(args, "batch", None):
        if values:
            raise ValueError("use --batch alone with execution options")
        return {args.schema["batch"]["field"]: parse_json(sys.stdin.read())}

    stdin = None

    def decode(raw, field):
        nonlocal stdin
        kind = field["type"]
        if raw == "-" and (kind in ("json", "object") or field.get("multiline")):
            if stdin is None:
                stdin = sys.stdin.read()
            raw = stdin
        if kind == "object":
            return parse_object(raw)
        if kind == "json":
            return parse_json(raw)
        return raw

    for key, raw in values.items():
        field = args.schema["params"][key]
        values[key] = [decode(item, field) for item in raw] if field["repeat"] else decode(raw, field)
    return values


def run(work, args, *, project, adapter=None):
    options = ExecutionOptions(
        expected_revision=args.revision, request_id=getattr(args, "request_id", None),
        check=getattr(args, "check", False),
    )
    params = parameters(args)
    previous = params.pop("since", None) if args.action_name == "context" else None
    result = work.execute(Request(args.action_name, params), options=options)
    if args.action_name == "help" and "action" in result:
        import shlex
        from .commands import command

        needs = {k for k, v in result["params"].items() if v["required"] or v.get("choices")}
        needs.update(result.get("missing", []))
        alternatives = result.get("require_any", [])
        if alternatives and needs.isdisjoint(alternatives):
            needs.add(alternatives[0])
        for key in list(needs):
            if key in result["params"]:
                needs.update(result["params"][key].get("requires", []))
        usage = command(result["action"], result, {}, needs=needs)
        for option in result["required_options"]:
            usage.extend(["--" + option.replace("_", "-"), "<" + option + ">"])
        return {**result, "usage": shlex.join(usage)}
    python = os.environ.get("TRELLIS_PYTHON") or sys.executable
    result = render_result(result, project, python, previous=previous, brief=params.get("brief", False))
    if adapter is None:
        return result
    if "member_entry" in result and not result.get("reused"):
        record = result["assignment"]
        result["call"] = adapter.spawn({
            "role": record["role"], "project": str(project), "assignment_id": record["assignment_id"],
            "work_id": result["work_id"], "entry": result["member_entry"],
        })
    if "operation" in result:
        result = result.copy()
        result["call"] = adapter.proposal(result.pop("operation"))
    return result
