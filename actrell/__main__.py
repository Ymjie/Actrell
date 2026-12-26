#!/usr/bin/env python3
"""Run Actrell from the Skill directory or with python -m actrell."""

import argparse
import json
import sys
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

if not __package__:
    # Bind this exact Skill's package, even through a symlink or a renamed checkout.
    spec = spec_from_file_location("actrell", Path(__file__).resolve().with_name("__init__.py"))
    package = module_from_spec(spec)
    sys.modules["actrell"] = package
    spec.loader.exec_module(package)

from actrell import InvalidRequest, Runtime
from actrell.interaction import failure
from actrell.kernel.payload import DEFINITION_LIMIT, check_size
from actrell.kernel.values import decode
from actrell.tools import GUIDE, TOOLS, invoke


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidRequest(message[:240], code="cli.arguments", category="cli", command=self.prog,
                             usage=" ".join(self.format_usage().split()))


def parse_args():
    parser = Parser(prog="actrell", description="Actrell 7 · start / read / act")
    parser.add_argument("--project", default=".")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("config", "mcp", "instances"):
        commands.add_parser(name)
    discover = commands.add_parser("architectures")
    discover.add_argument("name", nargs="?")
    discover.add_argument("--ref")
    trust = commands.add_parser("trust")
    trust.add_argument("name", nargs="?")
    trust.add_argument("--version")
    trust.add_argument("--revoke", action="store_true")
    commands.add_parser("trials").add_argument("--remove")
    definitions = commands.add_parser("definitions")
    definitions.add_argument("name")
    mode = definitions.add_mutually_exclusive_group()
    for flag in ("ref", "select", "export"):
        mode.add_argument("--" + flag)
    mode.add_argument("--diff", nargs=2)
    definitions.add_argument("--expected-revision", type=int)
    definitions.add_argument("--output")
    definitions.add_argument("--overwrite")
    compiler = commands.add_parser("compile")
    compiler.add_argument("name")
    start = commands.add_parser("start", help=GUIDE["start"], description=GUIDE["start"])
    read = commands.add_parser("read", help=GUIDE["read"], description=GUIDE["read"])
    act = commands.add_parser("act", help=GUIDE["act"], description=GUIDE["act"])
    for sub in (start, read, act):
        sub.add_argument("--json", metavar="OBJECT", help="完整工具参数，- 读取标准输入")
    if any(arg == "--json" or arg.startswith("--json=") for arg in sys.argv[1:]):
        return parser.parse_args()
    start.add_argument("name", nargs="?")
    start.add_argument("inputs", nargs="?", metavar="JSON")
    start.add_argument("--definition-id")
    start.add_argument("--trial", action="store_true")
    for sub in (start, compiler):
        sub.add_argument("--definition", metavar="JSON")
        sub.add_argument("--version")
        sub.add_argument("--model")
        sub.add_argument("--check", action="store_true")
    read.add_argument("instance_id", nargs="?")
    read.add_argument("--ref")
    for flag in ("since", "offset", "limit"):
        read.add_argument("--" + flag, type=int)
    act.add_argument("instance_id")
    act.add_argument("action")
    act.add_argument("values", nargs="?", metavar="JSON")
    act.add_argument("--request-id")
    act.add_argument("--expected-revision", type=int)
    act.add_argument("--check", action="store_true")
    args, extra = parser.parse_known_args()
    field = {"start": "inputs", "act": "values"}.get(args.command)
    if field and getattr(args, field) is None and len(extra) == 1 and (extra[0] == "-" or extra[0].lstrip().startswith("{")):
        setattr(args, field, extra.pop())
    if extra:
        commands.choices[args.command].error("unrecognized arguments: " + " ".join(extra))
    return args


def parameters(raw, field):
    if raw is None:
        return {}
    # Allow pretty printing and escaped Unicode without buffering an unbounded stream.
    maximum = 16 * DEFINITION_LIMIT
    text = sys.stdin.read(maximum + 1) if raw == "-" else raw
    check_size(field, len(text), maximum)
    if not text.strip():
        raise InvalidRequest("empty JSON input", code="cli.empty", field=field, category="cli")
    try:
        params = decode(text)
    except json.JSONDecodeError as error:
        raise InvalidRequest(error.msg, code="cli.json", field=field, category="cli",
                             line=error.lineno, column=error.colno, position=error.pos) from error
    except (ValueError, RecursionError) as error:
        raise InvalidRequest(str(error), code="cli.json_value", field=field, category="cli") from error
    if not isinstance(params, dict):
        raise InvalidRequest("expected a JSON parameter object", code="cli.object", field=field, category="cli")
    return params


def run(args):
    runtime = Runtime(args.project)
    if args.command == "config":
        return runtime.configuration()
    if getattr(args, "json", None) is not None:
        return invoke(runtime, args.command, parameters(args.json, "arguments"))
    params = {key: value for key, value in vars(args).items()
              if key not in ("command", "project") and value is not None}
    fields = [key for key in ("inputs", "definition", "values") if key in params]
    if sum(params[key] == "-" for key in fields) > 1:
        raise InvalidRequest("stdin requested twice", code="cli.stdin")
    for field in fields:
        params[field] = parameters(params[field], field)
    if args.command in TOOLS:
        return invoke(runtime, args.command, params)
    return getattr(runtime, args.command)(**params)


def main():
    args = None
    try:
        args = parse_args()
        if args.command == "mcp":
            from actrell.mcp_server import serve
            serve(args.project)
            return 0
        with redirect_stdout(sys.stderr):
            result = run(args)
    except (ValueError, OSError, ImportError) as error:
        print(json.dumps(failure(error), ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 2 if args is None else 1
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
