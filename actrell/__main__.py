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
from actrell.tools import _invoke
from actrell.kernel.payload import DEFINITION_LIMIT, TEXT_LIMIT, check_size
from actrell.kernel.values import decode
from actrell.interaction import Presenter


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidRequest(message[:240], code="cli.arguments", category="cli", command=self.prog,
                             usage=" ".join(self.format_usage().split()))


def parse_args(guide):
    labels = guide.sections if guide else {}
    parser = Parser(prog="actrell", description=labels.get("cli.intro"))
    parser.add_argument("--project", default=".", help=labels.get("cli.project"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("mcp", help=labels.get("cli.mcp"))
    commands.add_parser("config", help=labels.get("cli.config"))

    architectures = commands.add_parser("architectures", help=labels.get("cli.architectures"))
    architectures.add_argument("name", nargs="?")
    architectures.add_argument("--ref")
    commands.add_parser("instances", help=labels.get("cli.instances"))

    trust = commands.add_parser("trust", help=labels.get("cli.trust"))
    trust.add_argument("name", nargs="?")
    trust.add_argument("--version")
    trust.add_argument("--revoke", action="store_true")
    trials = commands.add_parser("trials", help=labels.get("cli.trials"))
    trials.add_argument("--remove", metavar="TRIAL")
    definitions = commands.add_parser("definitions", help=labels.get("cli.definitions"),
                                      description=labels.get("definitions.guide"))
    definitions.add_argument("name")
    mode = definitions.add_mutually_exclusive_group()
    mode.add_argument("--ref", metavar="ID")
    mode.add_argument("--diff", nargs=2, metavar=("LEFT", "RIGHT"))
    mode.add_argument("--select", metavar="ID")
    mode.add_argument("--export", metavar="ID")
    definitions.add_argument("--expected-revision", type=int)
    definitions.add_argument("--output", metavar="DIR")
    definitions.add_argument("--overwrite", metavar="OLD_ID")
    compiler = commands.add_parser("compile", help=labels.get("cli.compile"))
    activate = commands.add_parser("activate", help=labels.get("cli.activate"))
    for command in (activate, compiler):
        command.add_argument("name")
        command.add_argument("--definition", metavar="JSON", help=labels.get("cli.definition"))
        command.add_argument("--version", help=labels.get("cli.version"))
        command.add_argument("--model", help=labels.get("cli.model"))
        command.add_argument("--check", action="store_true", help=labels.get("cli.check"))
    activate.add_argument("--definition-id", help=labels.get("cli.definition_id"))
    activate.add_argument("--trial", action="store_true", help=labels.get("cli.trial"))
    context = commands.add_parser("context", help=labels.get("cli.context"))
    context.add_argument("instance_id")
    context.add_argument("--ref")
    context.add_argument("--memory")
    context.add_argument("--offset", type=int, default=0)
    context.add_argument("--limit", type=int, default=20)
    advance = commands.add_parser("advance", help=labels.get("cli.advance"))
    propose = commands.add_parser("propose", help=labels.get("cli.propose"),
                                  description=labels.get("cli.proposal"))
    claim = commands.add_parser("claim", help=labels.get("cli.claim"))
    submit = commands.add_parser("submit", help=labels.get("cli.submit"))
    memory = commands.add_parser("memory", help=labels.get("cli.memory"))
    for command in (advance, propose, claim, submit, memory):
        command.add_argument("instance_id")
        command.add_argument("--request-id")
        command.add_argument("--expected-revision", type=int)
        command.add_argument("--check", action="store_true", help=labels.get("cli.check"))
    claim.add_argument("--limit", type=int)
    claim.add_argument("--work")
    submit.add_argument("claim")
    claim.add_argument("--by", default="host")
    submit.add_argument("--control", choices=("block", "resume", "release", "cancel"))
    submit.add_argument("--reason")
    memory.add_argument("memory_id", nargs="?")
    memory.add_argument("--content", help=labels.get("cli.content"))
    memory.add_argument("--version", type=int)
    for command in (activate, propose, submit):
        command.add_argument("params", nargs="?", metavar="JSON", help=labels.get("cli.params"))
    for name, command in commands.choices.items():
        command.epilog = labels.get("example." + name)
        command.formatter_class = argparse.RawDescriptionHelpFormatter
    args, extra = parser.parse_known_args()
    # argparse leaves an optional positional after intervening flags unconsumed.
    if extra and hasattr(args, "params") and args.params is None and len(extra) == 1:
        if extra[0] == "-" or extra[0].lstrip().startswith("{"):
            args.params = extra.pop()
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


def run(args, presenter):
    runtime = Runtime(args.project, _presenter=presenter)
    if args.command == "config":
        return runtime.configuration()
    params = {key: value for key, value in vars(args).items()
              if key not in ("command", "project") and value is not None}
    if params.get("definition") == params.get("params") == "-":
        raise InvalidRequest("stdin requested twice", code="cli.stdin", field="definition", category="cli")
    if "definition" in params:
        params["definition"] = parameters(args.definition, "definition")
    if args.command in ("activate", "propose", "submit"):
        field = {"activate": "inputs", "propose": "proposal", "submit": "values"}[args.command]
        params[field] = parameters(params.pop("params", None), field)
    if "work" in params:
        params["work_id"] = params.pop("work")
    if "memory" in params:
        params["memory_id"] = params.pop("memory")
    if params.get("content") == "-":
        params["content"] = sys.stdin.read(TEXT_LIMIT + 1)
        check_size("memory.content", len(params["content"]), TEXT_LIMIT)
        if not params["content"].strip():
            raise InvalidRequest("empty stdin", field="content", code="cli.empty", category="cli")
    return _invoke(runtime, args.command, params)


def main():
    args = None
    presenter = Presenter()
    try:
        args = parse_args(presenter.guide)
        if args.command == "mcp":
            from actrell.mcp_server import serve
            serve(args.project)
            return 0
        # Keep prints from project modules out of the JSON response.
        with redirect_stdout(sys.stderr):
            result = run(args, presenter)
    except (ValueError, OSError, ImportError) as error:
        failure = getattr(error, "feedback", None)
        if failure is None:
            failure = presenter.failure(error, None)
        if failure.get("category") == "cli" or failure.get("code") == "proposal.shape" or (
                args and args.command == "submit" and (args.control or failure.get("field") == "values")):
            params = failure["violation"]["parameters"]
            if "usage" in params:
                failure["usage"] = params.pop("usage")
            elif args and presenter.guide:
                failure["usage"] = presenter.guide.sections.get("example." + args.command)
        print(json.dumps(failure, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)
        return 2 if args is None else 1
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
