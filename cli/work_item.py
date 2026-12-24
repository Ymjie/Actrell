"""CLI syntax and routing. WorkItem and driver rules live behind the transaction boundary."""

import argparse
import contextlib
import io
import os
import sys
import time

from ..core import delivery, lifecycle, registration, sessions
from ..core.declarations import parse_json
from ..core.state import ConcurrentChange, nonempty
from .project import ROOT


def add_selection(parser):
    parser.add_argument("--deliver", action="append", default=[], metavar="REF")
    parser.add_argument("--delivery", action="append", default=[], help="signed delivery request ID, repeat for batches")


def detail_options(parser, detail):
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--brief", dest="brief", action="store_true", help="show the compact view (default)")
    view.add_argument("--detail", dest="brief", action="store_false", help=detail)
    parser.set_defaults(brief=True)


def commands(group):
    start = group.add_parser("activate", help="create a persistent work item")
    start.add_argument("--outcome", required=True)
    start.add_argument("--workspace")
    start.add_argument("--delivery-dir", help="publish the accepted files here before completion")
    start.add_argument("--constraint", action="append", default=[], help="free-text task restriction")
    start.add_argument("--criterion", action="append", default=[], help="condition to verify at acceptance")
    start.add_argument("--expect", action="append", default=[], help="expected output name")
    switch = group.add_parser("transition", help="seal this stage and start the next architecture")
    for cmd in (start, switch):
        for field in ("architecture", "name", "reason"):
            cmd.add_argument("--" + field, required=cmd is switch)
        cmd.add_argument("--by", choices=("user", "model"))
        cmd.add_argument(
            "--require", action="append", default=[], metavar="FEATURE",
            help="architecture feature required in this and later stages, e.g. delegation",
        )
        cmd.add_argument(
            "--stage-require", action="append", default=[], metavar="FEATURE",
            help="architecture feature required in this stage only",
        )
    switch.add_argument("--check", action="store_true")
    switch.add_argument("--carry", action="append", default=[], metavar="REF")
    switch.add_argument("--request-id")
    context = group.add_parser("context", help="show current duties, inputs and output root")
    context.add_argument("--wait-bound", type=float, default=0, metavar="SECONDS")
    context.add_argument("--brief", action="store_true")
    status = group.add_parser("status", help="inspect progress and optional preflight")
    detail_options(status, "include evidence, assignments, and stage history")
    add_selection(status)
    team = group.add_parser("team", help="see the visible assignment tree and receipt status")
    for query in (status, team):
        query.add_argument("--stage", help="inspect a stage by ID")
    artifacts = group.add_parser("artifacts", help="inspect accessible versions")
    artifacts.add_argument("--ref", action="append", default=[])
    detail_options(artifacts, "include paths, digests, and registration records")
    resume = group.add_parser("resume", help="reconcile sessions and pending deliveries")
    live = resume.add_mutually_exclusive_group()
    live.add_argument("--live-session", action="append")
    live.add_argument("--no-live-sessions", action="store_true")
    for action in ("block", "cancel", "decide"):
        group.add_parser(action).add_argument("reason")
    for action in ("add-input", "publish", "evidence"):
        cmd = group.add_parser(action, help="register one item or --batch - --request-id ID")
        cmd.add_argument("--batch", choices=["-"], help="read a JSON array from stdin")
        cmd.add_argument("--request-id")
        if action == "evidence":
            cmd.add_argument("criterion", nargs="?")
            cmd.add_argument("--basis")
            cmd.add_argument("--ref", action="append", default=[])
            cmd.add_argument("--receipt")
        else:
            cmd.add_argument("name", nargs="?")
            cmd.add_argument("path", nargs="?", help="original path or file relative to the current output root")
            cmd.add_argument("--format")
            if action == "publish":
                cmd.add_argument("--source", action="append", default=[], metavar="REF")
    finish = group.add_parser("finish", help="check evidence and optionally complete the work item")
    add_selection(finish)
    finish.add_argument("--check", action="store_true")
    finish.add_argument("--request-id", help="retrieve the same successful completion on retry")
    deliver = group.add_parser("deliver", help="copy approved versions into a new directory")
    deliver.add_argument("--request-id", required=True)
    deliver.add_argument("--ref", required=True, action="append", metavar="REF[=RELATIVE_PATH]")
    deliver.add_argument("--batch-dir", help="publish this batch in a named child of the delivery directory")
    delegate = group.add_parser("delegate", help="prepare a role-based assignment for the host")
    delegate.add_argument("role")
    delegate.add_argument("--responsibility", required=True)
    delegate.add_argument("--question", required=True)
    delegate.add_argument("--output-dir")
    for name in ("input", "constraint", "exclude-session", "supersede"):
        delegate.add_argument("--" + name, action="append", default=[])
    for action in ("bind", "handoff", "withdraw", "session"):
        cmd = group.add_parser(action)
        cmd.add_argument("--assignment", required=True)
        if action != "session":
            cmd.add_argument("--session-id", required=action != "withdraw")
        if action == "bind":
            cmd.add_argument("--thread-id")
        elif action == "handoff":
            cmd.add_argument("--summary", required=True)
            cmd.add_argument(
                "--ref", action="append", default=[], help="exact output version accepted by the parent"
            )
            cmd.add_argument("--verdict", choices=("accepted", "partial", "blocked"), default="partial")
        elif action == "withdraw":
            cmd.add_argument("--reason", required=True)
        else:
            cmd.add_argument("action")
            cmd.add_argument("--message")
            cmd.add_argument("--timeout-ms", type=int)
    for name in ("work", "coord"):
        cmd = group.add_parser(name, help="run an action defined by the current architecture")
        cmd.add_argument("--stage", help="read a stage by ID")
        cmd.add_argument("arguments", nargs=argparse.REMAINDER)
    native = group.add_parser("native", help="sync the work item with the host or bind a native ID")
    native.add_argument("action", choices=("get", "create", "bind", "complete"))
    native.add_argument("--id")


def read_rows(args):
    if args.command == "evidence":
        item = {"criterion": args.criterion, "basis": args.basis, "refs": args.ref, "receipt": args.receipt}
    else:
        item = {"name": args.name, "path": args.path, "format": args.format}
        if args.command == "publish":
            item["sources"] = args.source
    if not args.batch:
        return [item]
    if any(value is not None and value != [] for value in item.values()) or not args.request_id:
        raise ValueError("use --batch - --request-id ID alone, with a JSON array on stdin")
    rows = parse_json(sys.stdin.read())
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty JSON array")
    return rows


def prepare_delegate(work_item, args, adapter):
    result = sessions.delegate(work_item, args)
    record = result["assignment"]
    entry = [
        os.environ.get("TRELLIS_PYTHON") or sys.executable, "-IBS", str(ROOT / "trellis"),
        "--project", work_item.data["project"], "--work", result["work_id"],
        "--as", record["assignment_id"], f"--member-key={result.pop('member_key')}",
    ]
    result["member_entry"] = entry
    if adapter is not None:
        result["call"] = adapter.spawn({
            "role": record["role"], "project": work_item.data["project"],
            "assignment_id": record["assignment_id"], "work_id": result["work_id"], "entry": entry,
        })
    return result


def dispatch(work_item, args, adapter):
    cmd = args.command
    selected = getattr(args, "stage", None)
    if selected and work_item.assignment:
        raise ValueError("stage inspection requires the main session. Omit --stage to inspect the current assignment")
    if selected and selected not in work_item.data["stages"]:
        raise ValueError(f"unknown stage {selected!r}. Use status --detail to list stage IDs")
    if cmd not in ("bind", "handoff", "transition", "finish", *registration.FIELDS):
        work_item.check_revision()
    if cmd in registration.FIELDS:
        return registration.register(work_item, args)
    if cmd == "context":
        return work_item.response(**work_item.context(brief=args.brief))
    if cmd == "artifacts":
        return work_item.artifacts.view(args.ref, brief=args.brief)
    if cmd == "team":
        return sessions.team(work_item, selected)
    if cmd == "delegate":
        return prepare_delegate(work_item, args, adapter)
    if cmd in ("bind", "handoff", "withdraw", "session"):
        result = sessions.observe(work_item, args)
        if cmd == "session" and adapter is not None:
            result["call"] = adapter.session(**result.pop("operation"))
        return result
    if cmd in ("status", "resume"):
        return lifecycle.status(work_item, args)
    if cmd == "transition":
        return lifecycle.transition(work_item, args)
    if cmd == "native":
        result = lifecycle.native(work_item, args)
        if "operation" in result:
            result["call"] = adapter.native_sync(**result.pop("operation"))
        return result
    if cmd == "finish":
        return lifecycle.finish(work_item, args)
    if cmd in ("work", "coord"):
        return lifecycle.coordinate(work_item, cmd, args.arguments, selected)
    if cmd in ("block", "cancel", "decide"):
        return lifecycle.manage(work_item, args)
    raise ValueError("unsupported work item command")


def run(store, args, *, adapter=None):
    for field in ("request_id", "delivery"):
        value = getattr(args, field, None)
        if value is not None:
            setattr(args, field, [nonempty(item) for item in value] if isinstance(value, list) else nonempty(value))
    if args.command == "transition" and not args.check and (not args.request_id or args.revision is None):
        raise ValueError("transition needs --revision and --request-id. Use --check to preview")
    if args.command in registration.FIELDS:
        args.rows = read_rows(args)
    if args.command == "context" and store.actor != "main":
        waiting = sessions.wait_bound(store, args.wait_bound)
        if waiting:
            return waiting
    for attempt in range(10):
        try:
            work_item = store.load()
            if args.command == "deliver":
                result = delivery.reserve(work_item, args)
                if result is not None:
                    return result
                return delivery.recover(store, args.request_id)
            if args.command == "resume":
                work_item = lifecycle.resume_pending(work_item)
            # A driver may emit its own output. Publish it only after a successful commit.
            buffer = io.StringIO()
            try:
                with contextlib.redirect_stdout(buffer):
                    result = dispatch(work_item, args, adapter)
            except SystemExit:
                sys.stdout.write(buffer.getvalue())
                raise
            store.commit(work_item)
            sys.stdout.write(buffer.getvalue())
            return result
        except ConcurrentChange:
            if args.command in ("work", "coord") and "-" in args.arguments:
                raise ValueError("concurrent update, retry with the original input") from None
            time.sleep(0.01 * (attempt + 1))
    raise ValueError("concurrent update, retry against the latest revision")
