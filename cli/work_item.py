"""Render registered and instance-scoped request schemas as command lines."""

import argparse
import sys

from ..capabilities import ExecutionOptions, Request
from ..kernel import parse_json, parse_object
from ..presentation import field_option, present_result


OPTIONS = {
    "check": "preview the request without committing",
    "request_id": "reuse this ID to retry the same request",
    "stage": "inspect an earlier stage by ID",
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


def add_field(parser, key, field, *, batch=False):
    dest = "param:" + key
    options = {"help": field_help(field, batch), "default": argparse.SUPPRESS}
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
            opposite = "--detail" if key == "brief" else "--no-" + name[2:]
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
    for name, field in spec["params"].items():
        add_field(parser, name, field, batch=bool(batch))


def commands(group, schemas, extension_namespace):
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

    if not extension_namespace:
        return
    extension = group.add_parser(extension_namespace, help="run a declared architecture action", allow_abbrev=False)
    add_options(extension, OPTIONS)
    extension.add_argument("name")
    extension.add_argument("arguments", nargs=argparse.REMAINDER)


def extension_args(work, args):
    spec = work.extension_schema(args.name, stage=getattr(args, "stage", None))
    parser = argparse.ArgumentParser(prog=f"trellis {args.command} {args.name}", allow_abbrev=False)
    # The stage selects the schema, so it must be given before the action name.
    parser.set_defaults(action_name=spec["action"])
    render(parser, {**spec, "options": [key for key in spec["options"] if key != "stage"]})
    return parser.parse_args(args.arguments, namespace=args)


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
    if not hasattr(args, "schema"):
        args = extension_args(work, args)
    options = ExecutionOptions(
        expected_revision=args.revision, request_id=getattr(args, "request_id", None),
        check=getattr(args, "check", False), stage=getattr(args, "stage", None),
        instance_id=args.schema.get("instance_id"),
    )
    params = parameters(args)
    previous = params.pop("since", None) if args.action_name == "context" else None
    result = work.execute(Request(args.action_name, params), options=options)
    return present_result(result, project, adapter, previous=previous, brief=params.get("brief", False))
