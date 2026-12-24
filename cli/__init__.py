"""One portable command set. Concrete adapters and architecture loaders are wired here."""

from __future__ import annotations

import argparse
import json
from functools import partial
from pathlib import Path

from ..architectures import ARCHITECTURES, Architecture
from ..project import Project, ROOT
from ..capabilities import Actor, Request, Runtime
from . import work_item
from .discovery import overview


def capacity_value(value):
    count = int(value)
    if count < 0:
        raise argparse.ArgumentTypeError("use a nonnegative count")
    return count


def parser(host_name=None):
    cli = argparse.ArgumentParser(
        prog="trellis", allow_abbrev=False, description="Run actions provided by the installed Trellis capabilities."
    )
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
    commands = cli.add_subparsers(dest="command", required=True, metavar="COMMAND")
    commands.add_parser("hosts", help="list host adapters")
    commands.add_parser("architectures", help="list installed architectures")
    discover = commands.add_parser("discover", help="describe host features and architecture declarations")
    detail = discover.add_mutually_exclusive_group()
    detail.add_argument("--brief", dest="brief", action="store_true", default=True, help="show summaries (default)")
    detail.add_argument("--detail", dest="brief", action="store_false", help="include host and architecture declarations")
    work_item.commands(commands, Runtime.action_schemas(), Runtime.extension_namespace())
    return cli


def main(argv: list[str], *, host_name: str | None = None) -> int:
    cli = parser(host_name)
    args = cli.parse_args(argv)
    if not args.work and (args.actor != "main" or args.revision is not None):
        cli.error("--as and --revision require --work")
    if args.actor == "main" and args.member_key is not None:
        cli.error("--member-key requires --as")
    if args.actor != "main" and (args.host is not None or not args.member_key):
        cli.error("use the member's entry command with --as and --member-key")
    mode = getattr(args, "schema", {}).get("mode")
    if (args.command in ("hosts", "architectures", "discover") or mode == "create") and args.work:
        cli.error(f"{args.command} applies to the project, omit --work")
    project = Project(args.project)
    result = dispatch(cli, args, project, host_name)
    if isinstance(result, int):
        return result
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    if not isinstance(result, dict):
        return 0
    return int(bool(result.get("pending")) or (mode == "write" and result.get("ready") is False))


def dispatch(cli, args, project, host_name):
    capacity = {"remaining_slots": args.remaining_slots, "remaining_depth": args.remaining_depth}
    runtime = Runtime(project, partial(Architecture, project=project))
    adapter = None
    if args.actor != "main":
        actor = Actor(assignment_id=args.actor, member_key=args.member_key, **capacity)
    else:
        from .. import hosts

        if args.command == "hosts":
            return hosts.installed()
        if args.command == "architectures":
            return sorted(ARCHITECTURES)
        if not args.host:
            cli.error("select --host from the hosts command")
        if host_name is None and (script := hosts.entry_script(args.host)):
            cli.error(f"use the {args.host} adapter script: {script}")
        adapter = hosts.Host(args.host, project)
        if args.command == "discover":
            return overview(adapter.environment, brief=args.brief)
        actor = Actor(adapter.environment, **capacity)
        if getattr(args, "schema", {}).get("mode") == "create":
            return runtime.activate(Request(args.action_name, work_item.parameters(args)), actor=actor)
    if not args.work:
        cli.error("activate a work item and pass --work ID before the command")
    work = runtime.handle(args.work, actor=actor)
    return work_item.run(work, args, project=project.root, adapter=adapter)
