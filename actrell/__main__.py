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


def parse_args():
    guide = Presenter().guide
    labels = guide.sections if guide else {}
    parser = argparse.ArgumentParser(prog="actrell", description=labels.get("cli.intro"))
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
    activate = commands.add_parser("activate", help=labels.get("cli.activate"))
    activate.add_argument("name")
    activate.add_argument("--definition", metavar="JSON", help=labels.get("cli.definition"))
    activate.add_argument("--replace", type=int, help=labels.get("cli.replace"))
    activate.add_argument("--version", help=labels.get("cli.version"))
    activate.add_argument("--check", action="store_true")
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
    return parser.parse_args()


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
    if args.command == "activate":
        definition = parameters(args.definition) if args.definition is not None else None
        instance = runtime.activate(args.name, parameters(args.params), definition=definition,
                                    version=args.version, check=args.check, replace=args.replace)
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
    args = parse_args()
    try:
        # Keep prints from project modules out of the JSON response.
        with redirect_stdout(sys.stderr):
            result = run(args)
    except (ValueError, OSError, ImportError) as error:
        failure = getattr(error, "feedback", None)
        if failure is None:
            failure = Presenter().failure(error, args.command, instance=getattr(args, "instance_id", None),
                                          name=getattr(args, "name", None))
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
