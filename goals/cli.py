"""CLI adapter for goal-scoped actions. Legacy task sessions have a separate wire format."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .. import gateway
from ..catalog import APP_SCHEMA, read_json, search_capabilities
from ..discovery import Directory, public_fields
from ..interface import request_options
from ..operations import normalize_remainder
from . import sessions
from .invocation import ensure_free, invoke, reconcile
from .state import Store, activate, nonempty


def tool_options(cmd):
    cmd.add_argument("--operation")
    cmd.add_argument("--param", action="append", default=[], metavar="NAME=VALUE")
    cmd.add_argument("--input", action="append", default=[], metavar="PORT=REF")
    cmd.add_argument("--output", action="append", default=[], metavar="PORT=[NAME=]PATH")


def commands(group):
    discover = group.add_parser("discover", help="show host, architectures and apps or browse an app")
    discover.add_argument("application", nargs="?")
    discover.add_argument("--query", nargs="+")
    group.add_parser("describe", help="resolve one module, capability or optional task").add_argument("capability")
    group.add_parser("audit", help="compare promised public IDs with host discovery").add_argument("application")
    start = group.add_parser("activate", help="choose an architecture for a new goal")
    start.add_argument("--outcome", required=True)
    start.add_argument("--architecture", help="model selection")
    start.add_argument("--user-architecture", help="explicit user selection")
    start.add_argument("--application", help="optional legacy architecture fallback")
    start.add_argument("--persist", action="store_true")
    start.add_argument("--workspace", type=Path)
    for field in ("constraint", "criterion", "require"):
        start.add_argument("--" + field, action="append", default=[])
    group.add_parser("status", help="inspect current state and pending actions")
    group.add_parser("artifacts", help="read the goal's artifact index without loading drivers")
    resume = group.add_parser("resume", help="reconcile pending receipts and inspect compatibility")
    live = resume.add_mutually_exclusive_group()
    live.add_argument("--live-session", action="append", help="session in the current host listing")
    live.add_argument("--no-live-sessions", action="store_true")
    for action in ("block", "cancel", "decide"):
        group.add_parser(action).add_argument("reason")
    for action in ("add-input", "publish"):
        cmd = group.add_parser(action)
        cmd.add_argument("name")
        cmd.add_argument("path", type=Path)
        cmd.add_argument("--format", required=True)
        cmd.add_argument("--source", action="append", default=[])
    evidence = group.add_parser("evidence")
    evidence.add_argument("criterion")
    evidence.add_argument("--basis", required=True)
    evidence.add_argument("--ref", action="append", default=[])
    evidence.add_argument("--receipt")
    finish = group.add_parser("finish")
    finish.add_argument("--deliver", action="append", default=[])
    finish.add_argument("--check", action="store_true")
    invoke_cmd = group.add_parser("invoke", help="execute a published capability using its declared ports and parameters")
    invoke_cmd.add_argument("capability")
    invoke_cmd.add_argument("--request", metavar="JSON", help="input, output and parameters from describe.request_schema")
    tool_options(invoke_cmd)
    delegate = group.add_parser("delegate")
    delegate.add_argument("role")
    delegate.add_argument("--responsibility", required=True)
    delegate.add_argument("--question", required=True)
    delegate.add_argument("--task")
    for name in ("capability", "input", "constraint", "exclude-session"):
        delegate.add_argument("--" + name, action="append", default=[])
    delegate.add_argument("--output-dir", type=Path)
    withdraw = group.add_parser("withdraw")
    withdraw.add_argument("--assignment", required=True)
    withdraw.add_argument("--session-id")
    withdraw.add_argument("--reason", required=True)
    abandon = group.add_parser("abandon", help="close a pending operation after checking the host")
    abandon.add_argument("operation")
    abandon.add_argument("--reason", required=True)
    for name in ("work", "coord"):
        cmd = group.add_parser(name, help="architecture workspace or driver commands")
        cmd.add_argument("arguments", nargs=argparse.REMAINDER)
    native = group.add_parser("native", help="bind an actual host goal or prepare a native call")
    native.add_argument("action", choices=("get", "create", "bind", "complete"))
    native.add_argument("--id")


def discover(args, directory):
    if args.command == "discover":
        if args.application:
            return directory.browse(args.application, " ".join(args.query or []))
        return directory.overview()
    if args.command == "describe":
        return directory.describe(args.capability)
    if args.command == "audit":
        if directory.goal and directory.goal.assignment:
            raise ValueError("audit needs the main role")
        return directory.audit(args.application)


def material(args, directory):
    goal = directory.goal
    if args.command == "context" and args.task is None:
        if not goal:
            raise ValueError("context requires a goal or task ID")
        context = goal.context()
        if goal.assignment:
            context["interfaces"] = {key: directory.describe(key) for key in context["capabilities"]}
        return goal.response(**context)
    if goal and goal.assignment:
        request = goal.assignment
        modules = {key.rpartition(":")[0] for key in request["capabilities"]}
        if request["task_id"]:
            modules.add(request["task_id"].rpartition(":")[0])
        allowed_capability = args.command == "read" and args.task in request["capabilities"]
        if args.task != request["task_id"] and args.task not in modules and not allowed_capability:
            raise ValueError("resource outside assignment")
    if args.command == "read" and args.task.count(":") == 2:
        prefix, _, key = args.task.rpartition(":")
        module = directory.module(prefix)
        if key in module.tasks:
            view = gateway.TaskView(module, key)
        elif key in module.published:
            view = gateway.Resources(module)
        else:
            raise ValueError(f"unknown task or capability {args.task}. Use read {prefix} for module materials")
    elif args.task.count(":") == 1 and args.command in ("read", "export"):
        view = gateway.Resources(directory.module(args.task))
    else:
        module, key = gateway.resolve(args.task, directory.project, directory.architecture)
        view = gateway.TaskView(module, key, getattr(args, "role", None))
    if goal:
        goal.check_module(view.module)
    if args.command == "context":
        result = view.describe()
        if view.module.application.schema == APP_SCHEMA:
            keys = [f"{result['module_id']}:{tool}" for tool in result["tools"]]
            result["interfaces"] = {key: directory.describe(key) for key in keys}
        if goal:
            result["goal"] = goal.context()
        return result
    if args.command == "read":
        return {name: view.read(name) for name in args.names}
    directory.host.require("local-files")
    target = args.to
    if goal:
        goal.authorize("export", resource=args.resource)
        target = goal.output_path(target)
        goal.check_module(view.module, remember=True)
    else:
        legacy_authorize(directory.host, view.module, "export")
    path = view.export(args.resource, target)
    if goal:
        goal.changed("exported", path=str(path))
        return goal.response(path=str(path), **view.module.guidance({}))
    return {"path": str(path)}


def legacy_authorize(host, module, action, **details):
    host.require(*module.architecture.requires)
    module.architecture.authorize(action, {"identity": "main", "id": "main"}, {"assignments": {}}, **details)


def evidence(goal, args):
    goal.authorize("manage")
    if args.criterion not in goal.data["acceptance"]:
        raise ValueError("unknown acceptance criterion")
    if args.receipt and args.receipt not in goal.accepted():
        raise ValueError("expected a current accepted receipt")
    refs = args.ref or list(goal.data["latest"].values())
    for ref in refs:
        goal.artifact(ref)
    item = {"criterion": args.criterion, "basis": nonempty(args.basis), "refs": refs, "receipt": args.receipt}
    if item not in goal.data["evidence"]:
        goal.data["evidence"].append(item)
        goal.changed("evidence", criterion=args.criterion)
    return goal.response(evidence=item)


def status(goal, args):
    if goal.assignment:
        raise ValueError("use context for this assignment")
    data = goal.data
    resume = args.command == "resume"
    if resume and data["status"] not in ("complete", "cancelled"):
        goal.authorize("resume")
        for op in data["operations"].values():
            if op["status"] == "pending":
                reconcile(goal, op)
        if data["status"] == "blocked" and not goal.diagnose()["issues"]:
            data["status"] = "active"
            goal.changed("resumed")
    report = goal.diagnose()
    info = {k: data[k] for k in ("native", "decisions", "evidence", "assignments", "versions")}
    info["operations"] = {k: op["status"] for k, op in data["operations"].items()}
    info["accepted"] = sorted(goal.accepted())
    if report["pending_assignments"]:
        bound = {s for s in report["pending_assignments"].values() if s}
        if resume and (args.no_live_sessions or args.live_session):
            live = set(args.live_session or [])
            info["live_sessions"] = sorted(bound & live)
            info["unconfirmed_sessions"] = sorted(bound - live)
        else:
            info["verify_sessions"] = sorted(bound)
    return goal.response(**goal.context(), **report, **info)


def manage(goal, args):
    cmd, data = args.command, goal.data
    if cmd not in ("publish", "add-input"):
        action = {"cancel": "cancel", "abandon": "reconcile"}.get(cmd, "manage")
        goal.authorize(action)
    if cmd in ("add-input", "publish"):
        original = cmd == "add-input"
        if original and args.source:
            raise ValueError("an original input has no sources")
        if original:
            goal.authorize("manage", name=args.name, path=str(args.path))
            path = args.path.expanduser().resolve(strict=True)
        else:
            goal.authorize("publish", name=args.name, path=str(args.path), sources=args.source)
            path = goal.output_path(args.path)
        ensure_free(goal, args.name, path)
        artifact = goal.register(args.name, args.format, path, args.source, original=original)
        goal.changed(cmd, ref=artifact["ref"])
        return goal.response(artifact=artifact)
    if cmd == "abandon":
        operation = data["operations"].get(args.operation)
        if not operation or operation["status"] != "pending":
            raise ValueError("expected a pending operation")
        reconcile(goal, operation)
        if operation["status"] == "pending":
            operation.update(status="abandoned", reason=nonempty(args.reason))
            goal.changed("abandoned", id=args.operation)
        return goal.response(operation=operation["status"])
    data["decisions"].append({"action": cmd, "reason": nonempty(args.reason), "revision": data["revision"] + 1})
    if cmd == "block":
        data["status"] = "blocked"
    elif cmd == "cancel":
        report = goal.diagnose()
        data["status"] = "cancelling" if report["pending_assignments"] or report["pending_operations"] else "cancelled"
    goal.changed(data["status"] if cmd != "decide" else "decision")
    return goal.response(**goal.diagnose())


def native(goal, args):
    data = goal.data
    goal.host.require("native-goal", proposal=True)
    if goal.assignment:
        raise ValueError("main session only")
    if args.action == "bind":
        goal.authorize("manage")
        if data["native"] and data["native"] != args.id:
            raise ValueError("goal already bound")
        data["native"] = nonempty(args.id)
        goal.changed("native-bound")
        return goal.response(native=data["native"])
    if args.action == "complete" and (not data["native"] or data["status"] != "complete" or args.id != data["native"]):
        raise ValueError("finish and verify native goal identity before syncing")
    if args.action == "create":
        goal.authorize("manage")
        if data["native"]:
            raise ValueError("goal already bound")
    return goal.response(call=goal.host.native_goal(args.action, data["outcome"]))


def dispatch(goal, args):
    cmd = args.command
    if cmd in ("discover", "describe", "audit"):
        return discover(args, goal.catalog)
    if cmd in ("context", "read", "export"):
        return material(args, goal.catalog)
    if cmd in ("status", "resume"):
        return status(goal, args)
    if cmd == "native":
        return native(goal, args)
    if cmd == "delegate":
        return sessions.delegate(goal, args)
    if cmd in ("bind", "session", "handoff", "withdraw"):
        return sessions.observe(goal, args)
    if cmd == "evidence":
        return evidence(goal, args)
    if cmd == "finish":
        return goal.finish(args.deliver, args.check)
    if cmd == "work":
        goal.authorize("workspace")
        result = goal.architecture.driver.workspace(goal.actor, goal.data, normalize_remainder(args.arguments))
        if "action" in result:
            goal.changed("workspace", action=result["action"])
        return goal.response(work=result)
    if cmd in ("coord", "command"):
        goal.authorize("command")
        if goal.directory is None:
            raise ValueError("coord needs a persistent goal")
        values = normalize_remainder(args.arguments)
        if cmd == "command":
            gateway.resolve(args.task, goal.host.project, goal.architecture)
            values.insert(0, args.name)
        driver = goal.architecture.driver.commands().get(values[0] if values else None)
        if not driver:
            raise ValueError("unknown architecture command")
        code = driver(values[1:])
        if code == 0:
            goal.changed("command", name=values[0])
        return code
    if cmd in ("block", "cancel", "decide", "abandon", "add-input", "publish"):
        return manage(goal, args)
    if cmd == "list":
        module, task = gateway.resolve(args.task, goal.host.project, goal.architecture)
        return [public_fields(item) for item in search_capabilities(module.capabilities(task).values(), args.query)]
    raise ValueError("use delegate for a goal assignment")


def run(host, args, arguments):
    if not args.goal:
        if args.actor != "main" or args.revision is not None:
            raise ValueError("--as and --revision require --goal")
        if args.command == "activate":
            goal = activate(host, args)
            return goal.response(**goal.context())
        if args.command in ("read", "export", "context"):
            return material(args, Directory(host))
        if args.command in ("discover", "describe", "audit"):
            return discover(args, Directory(host))
        raise ValueError("activate a goal and pass --goal before this action")
    state = json.load(sys.stdin) if args.goal == "-" else None
    store = Store(host, args.goal, args.actor, args.revision, state)
    if args.command == "artifacts":
        data = read_json(store.directory / "goal.json") if store.directory else store.state
        store.validate(data)
        if args.actor != "main":
            raise ValueError("use context for this assignment")
        return {k: data[k] for k in ("goal_id", "revision", "latest", "artifacts")}
    if args.command == "invoke" and args.request is not None:
        if args.input or args.output or args.param or arguments:
            raise ValueError("use --request alone or separate port and parameter options")
        args.input, args.output, args.param = request_options(args.request)
    if args.command in ("invoke", "run"):
        return invoke(store, args, arguments)
    with store.edit() as goal:
        return dispatch(goal, args)
