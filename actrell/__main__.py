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

from actrell import ExecutionOptions, InvalidRequest, Runtime
from actrell.kernel.values import decode
from actrell.interaction import Presenter


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidRequest(message, code="cli.arguments", category="cli", command=self.prog)


def parse_args():
    guide = Presenter().guide
    labels = guide.sections if guide else {}
    parser = Parser(prog="actrell", description=labels.get("cli.intro"))
    parser.add_argument("--project", default=".", help=labels.get("cli.project"))
    commands = parser.add_subparsers(dest="command", required=True)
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
    args, extra = parser.parse_known_args()
    # argparse leaves an optional positional after intervening flags unconsumed.
    if extra and hasattr(args, "params") and args.params is None and len(extra) == 1:
        if extra[0] == "-" or extra[0].lstrip().startswith("{"):
            args.params = extra.pop()
    if extra:
        parser.error("unrecognized arguments: " + " ".join(extra))
    return args


def parameters(raw):
    if raw is None:
        return {}
    params = decode(sys.stdin.read() if raw == "-" else raw)
    if not isinstance(params, dict):
        raise InvalidRequest("expected a JSON parameter object")
    return params


def run(args):
    runtime = Runtime(args.project)
    if args.command == "config":
        return runtime.configuration()
    if args.command == "architectures":
        return runtime.architectures(args.name, ref=args.ref)
    if args.command == "trust":
        return runtime.trust(args.name, version=args.version, revoke=args.revoke)
    if args.command == "instances":
        return runtime.instances()
    if args.command == "trials":
        return runtime.trials(remove=args.remove)
    if args.command == "definitions":
        return runtime.definitions(args.name, ref=args.ref, select=args.select, diff=args.diff,
                                   expected_revision=args.expected_revision, export=args.export,
                                   output=args.output, overwrite=args.overwrite)
    if args.command in ("compile", "activate"):
        definition = parameters(args.definition) if args.definition is not None else None
        if args.command == "compile":
            return runtime.compile(args.name, definition=definition, version=args.version,
                                   check=args.check, model=args.model)
        instance = runtime.activate(args.name, parameters(args.params), definition=definition,
                                    version=args.version, check=args.check, definition_id=args.definition_id,
                                    model=args.model, trial=args.trial)
        if args.check:
            return instance
        try:
            return instance.context()
        except (ValueError, OSError) as error:
            # Creation has already committed. Keep the ID so callers can resume it.
            return {"instance_id": instance.id, "context_error": str(error)}

    instance = runtime.open(args.instance_id)
    if args.command == "context":
        return instance.context(args.ref, memory_id=args.memory, offset=args.offset, limit=args.limit)
    options = ExecutionOptions(request_id=args.request_id, expected_revision=args.expected_revision,
                               check=args.check)
    if args.command == "advance":
        return instance.advance(options=options)
    if args.command == "propose":
        return instance.propose(parameters(args.params), options=options)
    if args.command == "claim":
        return instance.claim(args.limit, by=args.by, work_id=args.work, options=options)
    if args.command == "memory":
        content = sys.stdin.read() if args.content == "-" else args.content
        return instance.memory(args.memory_id, content=content, version=args.version, options=options)
    return instance.submit(args.claim, parameters(args.params),
                           control=args.control, reason=args.reason, options=options)


def main():
    args = None
    try:
        args = parse_args()
        # Keep prints from project modules out of the JSON response.
        with redirect_stdout(sys.stderr):
            result = run(args)
    except (ValueError, OSError, ImportError) as error:
        failure = getattr(error, "feedback", None)
        if failure is None:
            failure = Presenter().failure(error, getattr(args, "command", None), instance=getattr(args, "instance_id", None),
                                          name=getattr(args, "name", None))
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 2 if args is None else 1
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
