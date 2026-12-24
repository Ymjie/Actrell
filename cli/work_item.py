"""CLI syntax and routing. WorkItem and driver rules live behind the transaction boundary."""

import argparse
import os
import sys

from ..core import tasks
from ..core.requests import ACTIONS
from ..core.architectures import Request
from ..core.declarations import parse_json, parse_object
from ..core.executor import execute, task_context
from ..core.state import nonempty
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
    context.add_argument("--since", help="previous member context as JSON, or - for stdin")
    status = group.add_parser("status", help="inspect progress and optional preflight")
    detail_options(status, "include evidence, assignments, and stage history")
    add_selection(status)
    team = group.add_parser("team", help="see the visible assignment tree and receipt status")
    detail_options(team, "include original replies and handoff decisions for review")
    for query in (status, team):
        query.add_argument("--stage", help="inspect a stage by ID")
    artifacts = group.add_parser("artifacts", help="inspect accessible versions")
    artifacts.add_argument("--ref", action="append", default=[])
    detail_options(artifacts, "include paths, digests, and registration records")
    resume = group.add_parser("resume", help="reconcile sessions and pending deliveries")
    resume.add_argument("--request-id")
    live = resume.add_mutually_exclusive_group()
    live.add_argument("--live-session", action="append")
    live.add_argument("--no-live-sessions", action="store_true")
    for action in ("block", "cancel", "decide"):
        cmd = group.add_parser(action)
        cmd.add_argument("reason")
        cmd.add_argument("--request-id")
        cmd.add_argument("--check", action="store_true")
    for action in ("add-input", "publish", "evidence"):
        cmd = group.add_parser(action, help="register one item or --batch - --request-id ID")
        cmd.add_argument("--check", action="store_true")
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
    deliver.add_argument("--check", action="store_true")
    deliver.add_argument("--ref", required=True, action="append", metavar="REF[=RELATIVE_PATH]")
    deliver.add_argument("--batch-dir", help="publish this batch in a named child of the delivery directory")
    delegate = group.add_parser("delegate", help="prepare a role-based assignment for the host")
    delegate.add_argument("role")
    delegate.add_argument("--responsibility", required=True)
    delegate.add_argument("--question", required=True)
    delegate.add_argument("--output-dir")
    delegate.add_argument("--task-key")
    delegate.add_argument("--output", dest="outputs", type=parse_json, action="append", default=[], metavar="JSON")
    delegate.add_argument("--request-id")
    delegate.add_argument("--check", action="store_true")
    for name in ("input", "constraint", "exclude-session", "supersede"):
        delegate.add_argument("--" + name, action="append", default=[])
    for action in ("bind", "receive", "handoff", "withdraw", "session"):
        cmd = group.add_parser(action)
        cmd.add_argument("--assignment", required=True)
        if action != "session":
            cmd.add_argument("--request-id")
            cmd.add_argument("--check", action="store_true")
            cmd.add_argument("--session-id", required=action != "withdraw")
        if action == "bind":
            cmd.add_argument("--thread-id")
        elif action == "receive":
            cmd.add_argument("--turn-id", required=True)
            cmd.add_argument("--message", required=True, help="original reply text or - for stdin")
        elif action == "handoff":
            cmd.add_argument("--summary", help="parent's decision summary")
            cmd.add_argument("--reply-id", help="original reply selected by the direct parent")
            cmd.add_argument("--message", help="record an original message in the same transaction, - for stdin")
            cmd.add_argument("--turn-id")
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
    coord = group.add_parser("coord", help="run a declared architecture action", allow_abbrev=False)
    coord.add_argument("--stage", help="inspect a stage by ID")
    coord.add_argument("--request-id")
    coord.add_argument("--check", action="store_true")
    coord.add_argument("name")
    coord.add_argument("arguments", nargs=argparse.REMAINDER)
    native = group.add_parser("native", help="sync the work item with the host or bind a native ID")
    native.add_argument("action", choices=("get", "create", "bind", "complete"))
    native.add_argument("--id")
    native.add_argument("--request-id")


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


def prepare_delegate(store, result, adapter):
    record = result["assignment"]
    key = record["assignment_id"]
    project = str(store.project.root)
    entry = [
        os.environ.get("TRELLIS_PYTHON") or sys.executable, "-IBS", str(ROOT / "trellis"),
        "--project", project, "--work", result["work_id"],
        "--as", key, f"--member-key={store.entry_key(key)}",
    ]
    result["member_entry"] = entry
    if adapter is not None and not result.get("reused"):
        result["call"] = adapter.spawn({
            "role": record["role"], "project": project, "assignment_id": key,
            "work_id": result["work_id"], "entry": entry,
        })


def render_context(result):
    if result.get("pending"):
        result["retry"] = "context --wait-bound 15"
    publication = result.get("publication")
    if not publication:
        return result
    if len(publication["rows"]) > 1:
        command = ["publish", "--batch", "-", "--request-id", publication["request_id"]]
    else:
        output, = publication["rows"]
        command = ["publish", output["name"], output["path"], "--format", output["format"]]
        for source in output["sources"]:
            command.extend(["--source", source])
    result["publish_commands"] = [command]
    return result


def extension(store, args):
    data = store.read()
    stage = data["stages"].get(args.stage or data["current_stage"])
    if not stage:
        raise ValueError("unknown stage")
    model = store.load_model(stage["architecture"], settings=stage["settings"])
    spec = model.actions.get(args.name)
    if spec is None:
        raise ValueError(f"unknown architecture action: {args.name}")
    parser = argparse.ArgumentParser(prog=f"coord {args.name}", allow_abbrev=False)
    parser.add_argument("--request-id", default=args.request_id)
    parser.add_argument("--check", action="store_true", default=args.check)
    for key, field in spec.get("params", {}).items():
        options = {"required": field.get("required", False), "dest": key}
        kind = field.get("type", "str")
        if kind == "flag":
            options["action"] = "store_true"
        else:
            options["type"] = int if kind == "int" else str
            if field.get("repeat"):
                options.update(action="append", default=[])
        parser.add_argument("--" + key, **options)
    params = vars(parser.parse_args(args.arguments))
    request_id = params.pop("request_id")
    check = params.pop("check")
    stdin = None

    def value(raw):
        nonlocal stdin
        if raw == "-":
            if stdin is None:
                stdin = sys.stdin.read()
            raw = stdin
        return parse_json(raw)

    for key, field in spec.get("params", {}).items():
        if field.get("type") == "json" and params[key] is not None:
            params[key] = list(map(value, params[key])) if field.get("repeat") else value(params[key])
    return execute(store, Request("coord:" + args.name, params), request_id=request_id,
                   check=check, stage=args.stage, instance=stage["instance_id"])


def run(store, args, *, adapter=None):
    action = args.command
    if action == "coord":
        return extension(store, args)
    if action == "context":
        previous = None
        if args.since is not None:
            previous = parse_object(sys.stdin.read() if args.since == "-" else args.since)
        current = render_context(task_context(store, brief=args.brief, wait_bound=args.wait_bound))
        return tasks.changes(previous, current, brief=args.brief)
    controls = {
        "host", "work", "project", "actor", "revision", "member_key", "remaining_slots", "remaining_depth",
        "command", "request_id", "check", "stage", "wait_bound",
    }
    params = {key: value for key, value in vars(args).items() if key not in controls}
    if action in ("receive", "handoff") and params["message"] == "-":
        params["message"] = sys.stdin.read()
    if action == "receive":
        params["source"] = "caller_reported"
    if action == "handoff":
        params = {key: value for key, value in params.items() if value is not None}
    if action in ACTIONS and ACTIONS[action].batch:
        rows = read_rows(args)
        params = {"rows": rows} if args.batch else rows[0]
    if action == "native":
        action += ":" + params.pop("action")
    if "delivery" in params:
        params["delivery"] = [nonempty(item) for item in params["delivery"]]
    check = getattr(args, "check", False)
    result = execute(store, Request(action, params), request_id=getattr(args, "request_id", None),
                     check=check, stage=getattr(args, "stage", None))
    if action == "delegate" and not check:
        prepare_delegate(store, result, adapter)
    if action == "session" and adapter is not None:
        result["call"] = adapter.session(**result.pop("operation"))
    if action.startswith("native:") and "operation" in result:
        result["call"] = adapter.native_sync(**result.pop("operation"))
    if action in ("status", "resume"):
        return render_context(result)
    return result
