"""One portable command set. Concrete adapters and architecture loaders are wired here."""

from __future__ import annotations

import argparse
import json
from functools import partial
from pathlib import Path

from ..core.state import Store, activate
from . import goal
from .discovery import overview
from .models import Architecture
from .project import ROOT, Project


def capacity_value(value):
    count = int(value)
    if count < 0:
        raise argparse.ArgumentTypeError("use a nonnegative count")
    return count


def parser(host_name=None):
    cli = argparse.ArgumentParser(
        prog="trellis", allow_abbrev=False, description="Coordinate host sessions, artifact versions and evidence."
    )
    if host_name is None:
        cli.add_argument("--host", help="installed host adapter")
    else:
        cli.set_defaults(host=host_name)
    cli.add_argument("--project", type=Path, default=ROOT)
    cli.add_argument("--remaining-slots", type=capacity_value, help="host-reported slots for new members")
    cli.add_argument("--remaining-depth", type=capacity_value, help="host-reported depth for further delegation")
    cli.add_argument("--work", help="persistent goal ID")
    cli.add_argument("--revision", type=int, help="expected revision for a first commit")
    cli.add_argument("--as", dest="actor", default="main", help="bound assignment ID")
    cli.add_argument("--member-key", help="key provided in the member's direct core command")
    commands = cli.add_subparsers(dest="command", required=True, metavar="COMMAND")
    commands.add_parser("hosts", help="list host adapters")
    commands.add_parser("architectures", help="list installed architectures")
    commands.add_parser("migrate-work", help="convert an offline format-2 goal to a work item")
    discover = commands.add_parser("discover", help="describe host features and architecture declarations")
    goal.detail_options(discover, "include host and architecture declarations")
    goal.commands(commands)
    return cli


def main(argv: list[str], *, host_name: str | None = None) -> int:
    cli = parser(host_name)
    args = cli.parse_args(argv)
    if not args.work and (args.actor != "main" or args.revision is not None):
        cli.error("--as and --revision require --work")
    if args.actor == "main" and args.member_key is not None:
        cli.error("--member-key requires --as")
    if args.actor != "main" and (args.host is not None or not args.member_key):
        cli.error("use the member's direct core command with --as and --member-key")
    if args.command in ("hosts", "architectures", "discover", "activate") and args.work:
        cli.error(f"{args.command} applies to the project, omit --work")
    project = Project(args.project)
    capacity = {
        field: getattr(args, field) for field in ("remaining_slots", "remaining_depth") if getattr(args, field) is not None
    }
    load_model = partial(Architecture, project=project)
    if args.actor == "main":
        from .. import hosts

    if args.actor != "main":
        store = Store(
            None, args.work, load_model, args.actor, args.revision,
            project=project, member_key=args.member_key, capacity=capacity,
        )
        result = goal.run(store, args)
    elif args.command == "hosts":
        result = hosts.installed()
    elif args.command == "architectures":
        result = sorted(project.architectures())
    else:
        if not args.host:
            cli.error("select --host from the hosts command")
        if host_name is None and (script := hosts.entry_script(args.host)):
            cli.error(f"use the {args.host} adapter script: {script}")
        adapter = hosts.Host(args.host, project)
        host = adapter.environment
        if args.command == "migrate-work":
            if not args.work or args.revision is not None:
                cli.error("migrate-work requires --work LEGACY_ID")
            from .migration import migrate

            result = migrate(host, args.work)
        elif args.command == "discover":
            result = overview(host, brief=args.brief)
        elif args.command == "activate":
            result = activate(host, args, load_model, capacity=capacity)
        else:
            if not args.work:
                cli.error("activate a goal and pass --work ID before the command")
            store = Store(
                host, args.work, load_model, args.actor, args.revision,
                resuming=args.command == "resume", capacity=capacity,
            )
            result = goal.run(store, args, adapter=adapter)
    if isinstance(result, int):
        return result
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    if args.command in ("finish", "transition", "deliver"):
        return int(not result["ready"])
    if args.command == "context" and result.get("pending"):
        return 1
    return 0
