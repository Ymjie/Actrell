"""Portable request evaluation, optimistic retries and atomic commits."""

import shutil
import time
from contextlib import suppress
from copy import deepcopy
from secrets import token_hex
from types import SimpleNamespace
from uuid import uuid4

from . import acceptance, delivery, lifecycle, registration, replies, sessions
from .access import authorize, context
from .architectures import Decision, Request
from .artifacts import artifact_name, overlaps
from .declarations import names
from .policy import decide, observe, plain
from .requests import ACTIONS
from .state import WORK_SCHEMA, ConcurrentChange, Store, WorkItem, distinct, new_stage, nonempty
from .storage import write_json


def activate(host, args, load_model, *, capacity=None):
    project = host.project
    name, by = project.select(args.architecture, args.by, host=host, required=[*args.require, *args.stage_require])
    model = load_model(name)
    requirements = distinct(names(args.require, "features"))
    stage = new_stage(model, by, args.name or name, args.reason or by, 1, requirements, [], args.stage_require)
    model.require(host, stage["features"], by)
    work_id = "w-" + uuid4().hex
    workspace = project.directory(args.workspace or f"work/{work_id}")
    if overlaps(workspace, project.state) or (workspace.exists() and not workspace.is_dir()):
        raise ValueError("choose a workspace outside project state")
    destination = None
    if args.delivery_dir:
        folder = project.directory(args.delivery_dir)
        if overlaps(folder, project.state) or workspace.is_relative_to(folder):
            raise ValueError("invalid delivery directory")
        destination = str(folder)
    expected = [artifact_name(key) for key in args.expect]
    if len({name.casefold() for name in expected}) != len(expected):
        raise ValueError("duplicate expected name")
    outcome = nonempty(args.outcome)
    data = {
        "schema_version": WORK_SCHEMA,
        "work_id": work_id,
        "revision": 0,
        "status": "active",
        "project": str(project.root),
        "host": host.name,
        "host_features": sorted(host.supported),
        "recovery_actions": list(host.recovery_actions),
        "main_history": [host.identity()],
        "native": None,
        "workspace": str(workspace),
        "outcome": outcome,
        "constraints": names(args.constraint, "constraints"),
        "criteria": distinct(names(args.criterion, "criteria")),
        "requirements": requirements,
        "current_stage": "s1",
        "stages": {"s1": stage},
        "assignments": {},
        "replies": {},
        "artifacts": {},
        "latest": {},
        "expected": expected,
        "delivery_dir": destination,
        "deliveries": {},
        "requests": {},
        "member_requests": {},
        "decisions": [],
        "evidence": [],
    }
    store = Store(host, work_id, load_model, capacity=capacity)
    work_item = WorkItem(store, data, model)
    lifecycle.initialize(work_item)
    observe(work_item)
    response = work_item.response(**context(work_item))
    store.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    workspace_created = False
    try:
        try:
            workspace.mkdir(parents=True, mode=0o700)
            workspace_created = True
        except FileExistsError:
            if not workspace.is_dir() or workspace.resolve() != workspace:
                raise
        (store.directory / "work.lock").touch(mode=0o600)
        write_json(store.directory / "entry.json", {"seed": token_hex(32)})
        store.write(work_item)
    except BaseException:
        if not store.path.exists():
            shutil.rmtree(store.directory, ignore_errors=True)
            if workspace_created:
                with suppress(OSError):
                    workspace.rmdir()
        raise
    return response


def task_context(store, *, brief=False, wait_bound=0):
    request = Request("context", {"brief": brief})
    if store.actor == "main":
        return execute(store, request)
    data = sessions.wait_bound(store, wait_bound)
    item = data["assignments"][store.actor]
    envelope = {"work_id": store.work_id, "revision": data["revision"]}
    if item["status"] == "prepared":
        return {**envelope, "pending": "bind"}
    if item["status"] in ("withdrawn", "returned"):
        return {
            **envelope, "status": item["status"], "stop": True, "actions": [], "stage": item["stage"],
            "reason": item.get("reason") or item["reply"]["verdict"],
            "closed_revision": item.get("closed_revision", item.get("returned_revision")),
            "host_cleanup": item.get("host_cleanup"),
        }
    return evaluate(store.from_snapshot(data), request, None, False, None)


def query(work, request, stage):
    action = request.action
    if action == "context":
        return ACTIONS[action].handler(work, request.params)
    args = SimpleNamespace(command=action, stage=stage, **request.params)
    if action == "artifacts":
        return work.artifacts.view(args.ref, brief=args.brief)
    if action == "team":
        return sessions.team(work, stage, detail=not getattr(args, "brief", True))
    check = None
    if not stage and not work.assignment and work.data["status"] == "active":
        if args.deliver or args.delivery or (args.brief and "finish" in work.permissions):
            # Status describes committed facts even if preflight would close assignments.
            data = dict(work.data)
            data["stages"] = {**data["stages"], work.initial_stage: dict(work.stage)}
            data["assignments"] = deepcopy(data["assignments"])
            draft = WorkItem(work.store, data, work.architecture, host=work.host)
            draft.artifacts.files = work.artifacts.files
            finish = Request("finish", {"deliver": args.deliver, "delivery": args.delivery})
            try:
                check = evaluate(draft, finish, None, True, None)
            except ValueError as exc:
                if args.deliver or args.delivery:
                    raise
                check = {"gaps": [str(exc)]}
            for key in work.response():
                check.pop(key, None)
    return lifecycle.status(work, args, check)


def resume(work, args, pending):
    for key in pending:
        delivery.recover(work.store, key)
    return lifecycle.status(work.store.load(), args)


def replay(work, saved, action, key, params):
    if action == "deliver":
        return delivery.replay(work, key)
    result = dict(saved["result"])
    if action == "resume":
        result = resume(work, SimpleNamespace(command=action, **params), result["pending"])
    if action in ACTIONS and ACTIONS[action].batch:
        result["valid"] = registration.replay_valid(work, action, result)
    result.update(reused=True, committed_revision=saved["revision"], committed_stage=saved["stage"])
    return work.response(**result)


def dispatch(work, args, decision, selection):
    action = args.command
    if action.startswith("coord:"):
        return work.response(stage=work.stage["id"], coord=decision.result)
    if action == "receive":
        return replies.receive(work, args)
    if action in ("bind", "handoff", "withdraw", "session"):
        return sessions.update(work, args)
    if action == "transition":
        return lifecycle.transition(work, args)
    if action == "deliver":
        return delivery.reserve(work, args)
    if action == "finish":
        return lifecycle.finish(work, selection)
    if action == "resume":
        if work.data["status"] not in ("complete", "cancelled"):
            lifecycle.reconcile(work, args)
        pending = [key for key, item in work.data["deliveries"].items() if item["status"] == "pending"]
        return work.response(pending=pending)
    if action.startswith("native:"):
        args.action = action.partition(":")[2]
        return lifecycle.native(work, args)
    if action in ("block", "cancel", "decide"):
        return lifecycle.manage(work, args)
    raise ValueError(f"unknown action: {action}")


def action_mode(work, action, stage):
    if stage:
        if not action.startswith("coord:"):
            raise ValueError("stage inspection is read-only")
        work.attach(work.data["stages"][stage])
    if action.startswith("coord:"):
        declaration = work.architecture.actions.get(action.partition(":")[2])
        if not declaration:
            raise ValueError(f"unknown action: {action}")
        if stage and declaration["mode"] != "read":
            raise ValueError("stage inspection is read-only")
        return declaration["mode"]
    if action in ("session", "native:get", "native:create", "native:complete"):
        return "proposal"
    return "write"


def assignment_target(work, action, params):
    if action == "receive":
        assignment = work.data["assignments"].get(params["assignment"])
        if assignment and assignment["status"] in ("returned", "withdrawn"):
            work.attach(work.data["stages"][assignment["stage"]])
            return True
        return False
    if action not in ("session", "withdraw", "bind", "handoff") or work.assignment:
        return False
    record = work.data["assignments"].get(params["assignment"])
    if not record:
        return False
    cleanup = bool(record.get("host_cleanup")) and action in ("session", "withdraw")
    if cleanup or record["status"] == "returned" and action in ("bind", "handoff"):
        work.attach(work.data["stages"][record["stage"]])
    return cleanup


def plan_request(work, action, params, mode, cleanup):
    terminal_resume = action == "resume" and work.data["status"] in ("complete", "cancelled")
    authorize(work, action, read_only=mode == "read" or terminal_resume, cleanup=cleanup)
    if action == "receive" and cleanup:
        return Decision(), None
    if action == "handoff" and params.get("message") is not None:
        authorize(work, "receive")
    selection = None
    details = params
    if action == "finish":
        selection = acceptance.final_selection(work, params["deliver"], params["delivery"])
        details = {"deliver": selection.deliver, "delivery": selection.delivery_ids}
    elif action == "deliver":
        details = {**params, "deliver": [value.partition("=")[0] for value in params["ref"]]}
    elif action == "delegate":
        details = {**params, "identity": work.architecture.identity(params["role"])}
    decision = Decision() if terminal_resume else decide(work, Request(action, details))
    if (mode != "write" or work.stage["id"] != work.data["current_stage"]) and decision.operations:
        raise ValueError("read-only requests cannot perform operations")
    return decision, selection


def commit(work, action, request_id, params, args, result):
    if request_id:
        work.data["revision"] = work.base_revision + 1
        result["revision"] = work.data["revision"]
        result.setdefault("reused", False)
        work.remember(request_id, action, params, result)
    if action == "deliver":
        receipt = work.data["deliveries"][request_id]
        try:
            work.store.commit(work, prepare=lambda: delivery.prepare_staging(receipt))
        except BaseException:
            if "folder_id" in receipt and request_id not in work.store.read()["deliveries"]:
                delivery.discard_staging(receipt)
            raise
        return delivery.recover(work.store, request_id)
    work.store.commit(work)
    if action == "resume":
        return resume(work, args, result["pending"])
    return result


def preview_changes(work):
    for stage, changes in work.changes.items():
        for change in changes:
            details = plain(change.details)
            if work.assignment and change.event == "publish":
                details["sources"] = [ref for ref in details["sources"]
                                      if work.artifacts.visible(work.artifacts.items[ref])]
            yield {"stage": stage, "event": change.event, **details}


def evaluate(work, request, request_id, check, stage):
    action, params = request.action, request.params
    spec = ACTIONS.get(action)
    if spec:
        params = spec.normalize(request, request_id)
        request = Request(action, params)
    if stage and work.assignment:
        raise ValueError("stage inspection requires the main session")
    if stage and stage not in work.data["stages"]:
        raise ValueError(f"unknown stage {stage!r}")
    if action in ("team", "artifacts", "context", "status"):
        work.check_revision()
        return query(work, request, stage)
    mode = action_mode(work, action, stage)
    if mode != "write" and (request_id or check):
        raise ValueError("read actions have no commit or request ID")
    cleanup = assignment_target(work, action, params)
    if action in ACTIONS and ACTIONS[action].batch:
        params["rows"] = registration.normalize_rows(work, action, params["rows"])
    # The transport reports provenance. A retry through the other entrance is the same turn.
    payload = params
    if action == "receive":
        payload = {key: value for key, value in params.items() if key != "source"}
    if check:
        work.check_revision()
    elif saved := work.replay(request_id, action, payload):
        return replay(work, saved, action, request_id, payload)
    if action == "deliver" and not request_id:
        raise ValueError("delivery requires a request ID")
    if action == "transition" and not check and (not request_id or work.store.revision is None):
        raise ValueError("transition requires an expected revision and request ID")
    decision, selection = plan_request(work, action, params, mode, cleanup)
    if mode == "read":
        return work.response(stage=work.stage["id"], coord=decision.result)
    arguments = {} if action.startswith("coord:") else params
    if arguments.keys() & {"command", "request_id"}:
        raise ValueError("reserved request parameters")
    args = SimpleNamespace(command=action, request_id=request_id, **arguments)
    original = work.response()
    # A boundary must see the proposed closures before checking outstanding work.
    boundary = action in ("transition", "finish", "deliver", "cancel", "block")
    if boundary:
        sessions.apply_operations(work, decision.operations, delivery=action == "deliver")
    if spec:
        result = spec.handler(work, {**params, "command": action})
    else:
        result = dispatch(work, args, decision, selection)
    if not boundary and decision.operations and not (action in ("handoff", "receive") and result.get("reused")):
        sessions.apply_operations(work, decision.operations)
        result.update(work.response())
    if action.startswith("coord:"):
        work.changed("coord", action=action, params=params, result=decision.result)
        result.update(work.response())
    elif decision.result:
        result["decision"] = decision.result
    if work.closed:
        result["close_assignments"] = dict(work.closed)
    if result.get("ready") is False:
        return {**result, **original}
    if check:
        observe(work)
        return {**result, **original, "changes": list(preview_changes(work))}
    if mode == "proposal":
        return result
    return commit(work, action, request_id, payload, args, result)


def execute(store, request, *, request_id=None, check=False, stage=None, instance=None):
    """Retry a fully parsed request against the same target, without reading stdin."""
    if request_id is not None:
        request_id = nonempty(request_id)
    for attempt in range(10):
        work = store.load()
        target = work.data["stages"].get(stage or work.initial_stage)
        if target and instance and target["instance_id"] != instance:
            if request.action != "transition" or check:
                raise ValueError("target architecture instance changed")
        if target:
            instance = target["instance_id"]
        try:
            return evaluate(work, request, request_id, check, stage)
        except ConcurrentChange:
            time.sleep(0.01 * (attempt + 1))
    raise ValueError("concurrent update, retry against the latest revision")
