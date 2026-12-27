"""Parse and dispatch CLI arguments using the shared tool contracts."""

import argparse
import json
import sys
from contextlib import redirect_stdout

from actrell import InvalidRequest, Runtime
from actrell.interaction import failure
from actrell.interaction.guidance import AUTHORING_HINT
from actrell.kernel.payload import DEFINITION_LIMIT, check_size
from actrell.kernel.values import decode
from actrell.tools import GUIDE, TOOLS, invoke


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidRequest(message[:240], code="cli.arguments", category="cli", command=self.prog,
                             usage=" ".join(self.format_usage().split()))


def parse_args():
    parser = Parser(prog="actrell", description="Actrell 9.4 · start / read / act")
    parser.add_argument("--project", default=".")
    parser.add_argument("--profile", default="default")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("config", "instances"):
        commands.add_parser(name)
    commands.add_parser("mcp").add_argument("--instance", metavar="ID")
    discover = commands.add_parser("architectures", description=AUTHORING_HINT)
    discover.add_argument("name", nargs="?")
    discover.add_argument("--ref")
    discover.add_argument("--query")
    discover.add_argument("--replace")
    discover.add_argument("--version")
    trust = commands.add_parser("trust")
    trust.add_argument("name", nargs="?")
    trust.add_argument("--version")
    trust.add_argument("--revoke", action="store_true")
    commands.add_parser("trials").add_argument("--remove")
    maintenance = commands.add_parser("maintain")
    maintenance.add_argument("instance_id")
    maintenance.add_argument("action", nargs="?")
    maintenance.add_argument("--values", metavar="JSON")
    maintenance.add_argument("--request-id")
    maintenance.add_argument("--expected-revision", type=int)
    maintenance.add_argument("--check", action="store_true")
    definitions = commands.add_parser("definitions")
    definitions.add_argument("name")
    mode = definitions.add_mutually_exclusive_group()
    for flag in ("ref", "select", "export", "behavior", "reconstruct", "review"):
        mode.add_argument("--" + flag)
    definitions.add_argument("--report", metavar="JSON")
    mode.add_argument("--diff", nargs=2)
    definitions.add_argument("--expected-revision", type=int)
    definitions.add_argument("--output")
    definitions.add_argument("--overwrite")
    compiler = commands.add_parser("compile", description=AUTHORING_HINT)
    compiler.add_argument("name")
    compiler.add_argument("--definition", metavar="JSON")
    compiler.add_argument("--version")
    compiler.add_argument("--model")
    compiler.add_argument("--check", action="store_true")
    for name in TOOLS:
        operation = commands.add_parser(name, help=GUIDE[name], description=GUIDE[name])
        operation.add_argument("--json", required=True, metavar="OBJECT", help="完整工具参数，- 读取标准输入")
    return parser.parse_args()


def parameters(raw, field):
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
    runtime = Runtime(args.project, profile=args.profile)
    if args.command == "config":
        return runtime.configuration()
    if getattr(args, "json", None) is not None:
        return invoke(runtime, args.command, parameters(args.json, "arguments"))
    params = {key: value for key, value in vars(args).items()
              if key not in ("command", "project", "profile") and value is not None}
    if "definition" in params:
        params["definition"] = parameters(params["definition"], "definition")
    if "report" in params:
        params["report"] = parameters(params["report"], "report")
    if "values" in params:
        params["values"] = parameters(params["values"], "values")
    return getattr(runtime, args.command)(**params)


def main():
    args = None
    try:
        args = parse_args()
        if args.command == "mcp":
            from .mcp_server import serve
            serve(args.project, args.instance, profile=args.profile)
            return 0
        with redirect_stdout(sys.stderr):
            result = run(args)
    except (ValueError, OSError, ImportError) as error:
        print(json.dumps(failure(error), ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 2 if args is None else 1
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0
