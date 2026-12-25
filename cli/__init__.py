"""Select the work item's architecture before parsing its command arguments."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .. import Actor, Project, Request, Runtime
from ..architectures import ARCHITECTURES, lookup, select
from ..runtime import activation
from ..project import ROOT
from . import work_item
from .commands import render_context
from .discovery import overview


def capacity_value(value):
    count = int(value)
    if count < 0:
        raise argparse.ArgumentTypeError("use a nonnegative count")
    return count


def parser(host_name=None, *, preliminary=False):
    cli = argparse.ArgumentParser(prog="trellis", allow_abbrev=False, add_help=not preliminary,
                                  description="Select a project or use --work ID --help for its architecture commands.")
    if host_name is None:
        cli.add_argument("--host", help="installed host adapter")
    else:
        cli.set_defaults(host=host_name)
    cli.add_argument("--project", type=Path, default=ROOT)
    cli.add_argument("--remaining-slots", type=capacity_value, help="host-reported slots for new members")
    cli.add_argument("--remaining-depth", type=capacity_value, help="host-reported depth for further delegation")
    cli.add_argument("--work", help="persistent work item ID")
    cli.add_argument("--revision", type=int, help="expected revision for a first commit")
    cli.add_argument("--as", dest="actor", default="main", help="bound assignment ID")
    cli.add_argument("--member-key", help="key provided in the member's entry command")
    if preliminary:
        cli.add_argument("command", nargs="?")
    return cli


def project_commands(commands, model):
    commands.add_parser("hosts", help="list host adapters")
    commands.add_parser("architectures", help="list built-in architectures")
    discover = commands.add_parser("discover", help="describe host features and architectures")
    detail = discover.add_mutually_exclusive_group()
    detail.add_argument("--brief", dest="brief", action="store_true", default=True, help="show summaries (default)")
    detail.add_argument("--detail", dest="brief", action="store_false", help="include host and architecture details")
    work_item.commands(commands, {"activate": activation(model).describe()})


def participant(cli, args, project, host_name):
    capacity = {"remaining_slots": args.remaining_slots, "remaining_depth": args.remaining_depth}
    if args.actor != "main":
        if args.host is not None or not args.member_key:
            cli.error("use the member's entry command with --as and --member-key")
        return Actor(assignment_id=args.actor, member_key=args.member_key, **capacity), None
    if args.member_key is not None:
        cli.error("--member-key requires --as")
    if not args.host:
        cli.error("select --host from the hosts command")
    from .. import hosts

    if host_name is None and (script := hosts.entry_script(args.host)):
        cli.error(f"use the {args.host} adapter script: {script}")
    adapter = hosts.Host(args.host, project)
    return Actor(adapter.environment, **capacity), adapter


def dispatch(argv, host_name):
    target, remaining = parser(host_name, preliminary=True).parse_known_args(argv)
    cli = parser(host_name)
    commands = cli.add_subparsers(dest="command", required=True, metavar="COMMAND")
    if not target.work:
        project = Project(target.project)
        actor = adapter = None
        model = None
        if target.command == "activate":
            selector = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
            selector.add_argument("--architecture")
            selector.add_argument("--require", action="append", default=[])
            selection, _ = selector.parse_known_args(remaining)
            if selection.architecture:
                model = lookup(selection.architecture)
            elif "--help" in remaining or "-h" in remaining:
                if project.default in ARCHITECTURES:
                    model = lookup(project.default)
            else:
                actor, adapter = participant(cli, target, project, host_name)
                model_name, _ = select(actor.host, None, None, selection.require)
                model = lookup(model_name)
        project_commands(commands, model)
        args = cli.parse_args(argv)
        if args.actor != "main" or args.revision is not None:
            cli.error("--as and --revision require --work")
        if args.member_key is not None:
            cli.error("--member-key requires --as")
        if args.command == "hosts":
            from .. import hosts

            return hosts.installed(), None
        if args.command == "architectures":
            return sorted(ARCHITECTURES), None
        if actor is None:
            actor, adapter = participant(cli, args, project, host_name)
        if args.command == "discover":
            return overview(adapter.environment, brief=args.brief), None
        request = Request("activate", work_item.parameters(args))
        return render_context(Runtime(project).activate(request, actor=actor)), "create"

    project = Project(target.project)
    runtime = Runtime(project)
    if target.actor == "main" and ("--help" in argv or "-h" in argv):
        work_item.commands(commands, runtime.work_help(target.work))
        cli.parse_args(argv)
        cli.error("expected a help command")
    actor, adapter = participant(cli, target, project, host_name)
    work = runtime.handle(target.work, actor=actor)
    schemas = work.command_schemas()
    work_item.commands(commands, schemas)
    args = cli.parse_args(argv)
    return work_item.run(work, args, project=project.root, adapter=adapter), args.schema["mode"]


def main(argv: list[str], *, host_name: str | None = None) -> int:
    result, mode = dispatch(argv, host_name)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    if not isinstance(result, dict):
        return 0
    return int(bool(result.get("pending")) or (mode == "write" and result.get("ready") is False))
