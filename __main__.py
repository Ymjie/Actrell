"""Trellis host interface. Goals bind an installed collaboration architecture."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trellis import app_contract, gateway, hosts
from trellis.architecture import Application
from trellis.catalog import CatalogError, search_capabilities
from trellis.coordination import accept_handoff, assignment
from trellis.discovery import public_fields, requirements
from trellis.goals import cli as goal_cli
from trellis.operations import normalize_remainder
from trellis.project import Project, ROOT
from trellis.registry import Module, discover


def task_commands(commands, *, public: bool) -> None:
    context = commands.add_parser("context", help="resolve task resources and optional role")
    context.add_argument("--role")
    delegate = commands.add_parser("assignment", help="prepare a JSON request for a host session")
    delegate.add_argument("--question", required=True)
    delegate.add_argument("--input", type=Path, action="append", default=[])
    delegate.add_argument("--output-dir", type=Path)
    delegate.add_argument("--constraint", action="append", default=[])
    delegate.add_argument("--exclude-session", action="append", default=[])
    handoff = commands.add_parser("handoff", help="validate a host reply against an assignment on stdin")
    handoff.add_argument("--session-id", required=True)
    handoff.add_argument("--summary", required=True)
    handoff.add_argument("--artifact", type=Path, action="append", default=[])
    tools = commands.add_parser("list", help="list only the tools available to this task")
    tools.add_argument("--query")
    run = commands.add_parser("run", help="execute one registered tool and record the operation")
    for command in (context, delegate, tools, run):
        if not public:
            command.add_argument("module")
        if public and command is context:
            command.add_argument("task", nargs="?")
        else:
            command.add_argument("task")
    delegate.add_argument("role")
    run.add_argument("--run-dir", type=Path, required=True)
    if public:
        goal_cli.tool_options(run)
        handoff.add_argument("--assignment")
        handoff.add_argument("--verdict", choices=("accepted", "blocked", "partial"), default="partial")
    run.add_argument("tool")
    run.add_argument("arguments", nargs=argparse.REMAINDER)


def parser(options: argparse.ArgumentParser, extensions: dict) -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="trellis", parents=[options], description="Resolve tasks and coordinate local work.")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("hosts", help="list installed host adapters")
    commands.add_parser("architectures", help="list installed architectures")
    commands.add_parser("modules", help="list installed module IDs")
    init = commands.add_parser("init-app", help="create a runnable app in the project's apps directory")
    init.add_argument("application")
    init.add_argument("--module", default="documents")
    check = commands.add_parser("check", help="validate module descriptors and resources without execution")
    check.add_argument("module", nargs="?")
    check.add_argument("--strict", action="store_true", help="require the current app authoring contract")
    tasks = commands.add_parser("tasks", help="list one module's tasks")
    tasks.add_argument("module")
    task_commands(commands, public=False)
    for name in extensions:
        if name in commands.choices:
            raise CatalogError(f"reserved command name: {name}")
        commands.add_parser(name, help="architecture command", add_help=False)
    return cli


def host_parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="trellis", allow_abbrev=False, description="Discover capabilities and choose a goal architecture.")
    cli.add_argument("--host", required=True)
    cli.add_argument("--project", type=Path, default=ROOT)
    cli.add_argument("--available", help="comma-separated live host features")
    cli.add_argument("--goal", help="goal ID, or - for state on stdin")
    cli.add_argument("--revision", type=int)
    cli.add_argument("--as", dest="actor", default="main", help="bound assignment ID")
    commands = cli.add_subparsers(dest="command", required=True)
    goal_cli.commands(commands)
    commands.add_parser("tasks", help="discover task IDs and titles")
    task_commands(commands, public=True)
    read = commands.add_parser("read", help="read named task materials")
    read.add_argument("task")
    read.add_argument("names", nargs="+")
    export = commands.add_parser("export", help="copy a task resource to a new file")
    export.add_argument("task")
    export.add_argument("resource")
    export.add_argument("--to", type=Path, required=True)
    command = commands.add_parser("command", help="invoke a command offered by this task's architecture")
    command.add_argument("task")
    command.add_argument("name")
    command.add_argument("arguments", nargs=argparse.REMAINDER)
    bind = commands.add_parser("bind", help="attach the real host session to a prepared assignment on stdin")
    bind.add_argument("--session-id", required=True)
    bind.add_argument("--assignment")
    session = commands.add_parser("session", help="prepare a native tool call for a bound assignment on stdin")
    session.add_argument("action")
    session.add_argument("--assignment")
    session.add_argument("--message")
    session.add_argument("--timeout-ms", type=int)
    return cli


def emit(data: object) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def task_command(args: argparse.Namespace, module: Module, key: str, host: hosts.Host | None = None) -> int:
    if args.command == "context":
        emit(gateway.TaskView(module, key, args.role).describe() if host else module.context(key, args.role))
    elif args.command == "assignment":
        if host:
            goal_cli.legacy_authorize(host, module, "delegate", role=args.role)
        request = assignment(
            module, key, args.role, args.question, inputs=args.input,
            output_dir=args.output_dir, constraints=args.constraint, exclude_sessions=args.exclude_session,
        )
        emit(host.prepare(request) if host else request)
    elif args.command == "list":
        items = search_capabilities(module.capabilities(key).values(), args.query)
        if host:
            items = [public_fields(item) for item in items]
        emit(items)
    elif args.command == "run":
        if host:
            item = module.capabilities(key).get(args.tool)
            if not item:
                raise CatalogError(f"unavailable capability: {args.tool}")
            requirements(host, item, module.architecture)
            goal_cli.legacy_authorize(host, module, "invoke", capability=args.tool, effect=item["effect"])
            if args.operation or args.input or args.output or args.param:
                raise CatalogError("versioned calls need a goal")
        result = module.run(key, args.tool, normalize_remainder(args.arguments), args.run_dir)
        if host:
            fields = ("operation_id", "exit_code", "status", "stdout_path", "stderr_path", "error")
            result = {name: result[name] for name in fields}
        emit(result)
        return result["exit_code"]
    return 0


def host_main(argv: list[str]) -> int:
    frontend = host_parser()
    arguments = []
    if "--" in argv:
        index = argv.index("--")
        args = frontend.parse_args(argv[:index])
        arguments = argv[index + 1:]
        if hasattr(args, "arguments"):
            args.arguments.extend(arguments)
        elif args.command != "invoke":
            frontend.error("unexpected tool arguments")
    else:
        args = frontend.parse_args(argv)
    live = None if args.available is None else [x.strip() for x in args.available.split(",") if x.strip()]
    host = hosts.Host(args.host, Project(args.project), live)
    if args.command == "tasks":
        emit(gateway.tasks(host.project))
        return 0
    legacy = ("assignment", "bind", "session", "handoff", "command", "run", "list")
    if args.goal or args.command not in legacy or args.actor != "main" or args.revision is not None:
        result = goal_cli.run(host, args, getattr(args, "arguments", arguments))
        if isinstance(result, int):
            return result
        emit(result)
        if args.command in ("invoke", "run"):
            operation = result["operation"]
            return 0 if operation["status"] == "success" else (operation.get("exit_code") or 1)
        if args.command in ("finish", "audit"):
            return int(not result.get("ready", result.get("ok")))
        return 0
    if args.command in ("bind", "session", "handoff"):
        if args.assignment:
            raise ValueError("--assignment needs --goal")
        request = json.load(sys.stdin)
        if args.command == "bind":
            emit(host.bind(request, args.session_id))
        elif args.command == "session":
            emit(host.control(request, args.action, message=args.message, timeout_ms=args.timeout_ms))
        else:
            emit(host.handoff(request, args.session_id, summary=args.summary, artifacts=args.artifact))
        return 0
    module, key = gateway.resolve(args.task, host.project)
    if args.command == "command":
        goal_cli.legacy_authorize(host, module, "command")
        command = gateway.TaskView(module, key).commands.get(args.name)
        if command is None:
            raise CatalogError(f"unknown architecture command: {args.name}")
        return command(normalize_remainder(args.arguments))
    return task_command(args, module, key, host)


def main(argv: list[str]) -> int:
    options = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    options.add_argument("--host", help="use a host adapter and installed task IDs")
    options.add_argument("--app", type=Path, help="directory containing application.json")
    options.add_argument("--architecture", help="select an installed architecture for this invocation")
    options.add_argument("--project", type=Path, default=ROOT)
    # Only parse options before the command. Tool arguments belong to the selected tool.
    bootstrap = argparse.ArgumentParser(add_help=False, parents=[options], allow_abbrev=False)
    for option in ("--available", "--goal", "--as", "--revision"):
        bootstrap.add_argument(option)
    bootstrap.add_argument("rest", nargs=argparse.REMAINDER)
    selected, _ = bootstrap.parse_known_args(argv)
    if selected.host is not None:
        return host_main(argv)
    if selected.rest == ["hosts"]:
        emit(hosts.installed())
        return 0
    project = Project(selected.project)
    if selected.rest == ["architectures"]:
        emit(sorted(project.architectures()))
        return 0
    app = Application(selected.app, architecture=selected.architecture, project=project) if selected.app else None
    if app and selected.rest[:1] != ["check"]:
        app_contract.check_app(app)
    extensions = app.architecture.driver.commands() if app else {}
    cli = parser(options, extensions)
    args, extras = cli.parse_known_args(argv)
    if args.command == "init-app":
        if app or extras or args.architecture:
            cli.error("use [--project DIR] init-app ID [--module NAME]")
        path = app_contract.init_app(project, args.application, args.module)
        emit({"application": args.application, "path": str(path), "module": args.module})
        return 0
    if not app:
        cli.error("select an application with --app <directory>")
    if args.command in extensions:
        return extensions[args.command](extras)
    if extras:
        cli.error(f"unrecognized arguments: {' '.join(extras)}")
    if args.command == "modules":
        emit(discover(app))
        return 0
    if args.command == "handoff":
        emit(accept_handoff(app, json.load(sys.stdin), args.session_id, summary=args.summary, artifacts=args.artifact))
        return 0
    if args.command == "check":
        app.architecture.check()
        names = [args.module] if args.module else discover(app)
        if not names:
            raise CatalogError(f"no modules found under {app.modules}")
        issues = {}
        try:
            app_contract.check_app(app, strict=args.strict)
        except (OSError, ValueError) as exc:
            issues["application.json"] = str(exc)
        for name in names:
            try:
                module = Module(name, app)
                module.check(strict=args.strict)
                if args.strict:
                    gateway.Resources(module)
                    for task in module.tasks:
                        gateway.TaskView(module, task).describe()
            except (OSError, ValueError) as exc:
                issues[name] = str(exc)
        emit({"ok": not issues, "application": app.name, "schema_version": app.schema,
              "architecture": app.architecture.name,
              "modules": names, "issues": issues})
        return int(bool(issues))
    module = Module(args.module, app)
    if args.command == "tasks":
        emit({key: module.task(key)["title"] for key in module.tasks})
        return 0
    return task_command(args, module, args.task)


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (ValueError, OSError) as exc:
        print(f"trellis: {exc}", file=sys.stderr)
        raise SystemExit(2)
