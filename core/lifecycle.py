"""Stage boundaries, preflight, progress and reconciliation."""

from copy import deepcopy
from uuid import uuid4

from ..kernel.errors import InvalidState, PermissionDenied
from ..kernel.declarations import names
from ..kernel.values import distinct, nonempty
from . import acceptance, facts, sessions
from .access import context
from .architectures import Request, Selection
from .capabilities import required_uses
from .policy import decide


def new_stage(model, chosen_by, name, reason, number, requirements, inherited, local, required_uses):
    local = distinct(names(local, "stage requirements"))
    if missing := required_uses.difference(model.uses):
        raise InvalidState(f"{model.name} lacks required capabilities in uses: {sorted(missing)}")
    return {
        "id": f"s{number}",
        "name": nonempty(name),
        "architecture": model.name,
        "version": model.version,
        "chosen_by": chosen_by,
        "reason": nonempty(reason),
        "instance_id": "org-" + uuid4().hex,
        "settings": deepcopy(model.settings),
        "default_criterion": model.default_criterion,
        "uses": list(model.uses),
        "required_uses": sorted(required_uses),
        "status": "active",
        "inherited": inherited,
        "snapshot": None,
        "stage_requirements": local,
        "work_requirements": list(requirements),
        "features": distinct([*model.required_features, *requirements, *local]),
    }


def initialize(work, previous=None):
    params = {"outcome": work.ext("delegation")["outcome"], "previous": previous, "inherited": work.stage["inherited"]}
    decision = decide(work, Request("activate", params))
    sessions.apply_operations(work, decision.operations)
    work.changed("activated", previous=previous, result=decision.result)


def transition(work_item, args):
    if work_item.assignment:
        raise ValueError("transition requires the main session")
    name = nonempty(args["name"])
    reason = nonempty(args["reason"])
    data, origin = work_item.data, work_item.stage
    result = acceptance.evaluate(work_item, Selection("exit", tuple(args["carry"])))
    gaps = result["gaps"]
    requirements = distinct([*origin["work_requirements"], *args["require"]])
    if any(stage["name"] == name for stage in data["stages"].values()):
        gaps.append("choose a new stage name")
    try:
        target = work_item.store.load_model(args["architecture"])
        stage = new_stage(
            target,
            args["by"] or "model",
            name,
            reason,
            len(data["stages"]) + 1,
            requirements,
            distinct(args["carry"]),
            args["stage_require"],
            required_uses(data["extensions"]["evidence"]["criteria"], data["extensions"]["provenance"]["expected"], data["extensions"]["delivery"]["delivery_dir"], args["carry"]),
        )
        target.require(work_item.host, stage["features"])
    except (OSError, ValueError) as error:
        gaps.append(str(error))
    result.update(ready=not gaps, from_stage=origin["id"], architecture=args["architecture"], carry=args["carry"])
    if gaps:
        return work_item.response(**result)
    origin.update(status="sealed", sealed_revision=work_item.base_revision + 1, carry=distinct(args["carry"]),
                  acceptance=result.copy())
    work_item.changed("sealed", carry=args["carry"], next_stage=stage["id"])
    data["stages"][stage["id"]] = stage
    data["current_stage"] = stage["id"]
    data["extensions"]["delegation"]["host_features"] = sorted(work_item.host.supported)
    data["extensions"]["delegation"]["recovery_actions"] = list(work_item.host.recovery_actions)
    work_item.attach(stage, target)
    initialize(work_item, origin["id"])
    result.update(to_stage=stage["id"], required_features=stage["features"])
    return work_item.response(**result, reused=False)


def finish(work_item, args):
    check = acceptance.evaluate(work_item, args["selection"])
    if check["ready"]:
        work_item.data["status"] = "complete"
        work_item.ext("evidence")["completion"] = check.copy()
        work_item.ext("delivery").update(
            deliver=check["deliver"], delivery=check["delivery"], delivery_ids=check["delivery_ids"],
        )
        work_item.stage.update(status="complete", sealed_revision=work_item.base_revision + 1)
        work_item.changed("completed", selection=check)
    return work_item.response(**check)


def resume(work, args):
    if work.data["status"] not in ("complete", "cancelled"):
        reconcile(work, args)
    pending = [key for key, item in work.ext("delivery")["deliveries"].items() if item["status"] == "pending"]
    return work.response(pending=pending)


def reconcile(work_item, args):
    data = work_item.data
    if data["status"] == "blocked":
        data["status"] = "active"
        work_item.changed("resumed")
    if work_item.observation != data["extensions"]["delegation"]["main_history"][-1] and work_item.observation:
        data["extensions"]["delegation"]["main_history"].append(work_item.observation)
        work_item.changed("main-observed")
    if args["live_session"] or args["no_live_sessions"]:
        live = set(args["live_session"] or [])
        for key, item in data["extensions"]["delegation"]["assignments"].items():
            if item["status"] == "bound":
                verification = "reported-live" if item["session_id"] in live else "unconfirmed"
                if item.get("verification") != verification:
                    item["verification"] = verification
                    work_item.changed("session-observed", id=key, verification=verification)


def status(work_item, args):
    check = args.get("preflight")
    if work_item.assignment:
        if args["command"] == "status" and args["brief"] and not args["delivery"] and not args["deliver"]:
            return work_item.response(**context(work_item, brief=True))
        raise PermissionDenied("only brief status is available for this assignment")
    data = work_item.data
    resume = args["command"] == "resume"
    if not resume and args["stage"]:
        if args["delivery"] or args["deliver"]:
            raise ValueError("delivery preflight uses the current stage")
        stage = data["stages"][args["stage"]]
        details = (
            {}
            if args["brief"]
            else {k: [item for item in records if item["stage"] == args["stage"]] for k, records in (("evidence", data["extensions"]["evidence"]["evidence"]), ("decisions", data["extensions"]["delegation"]["decisions"]))}
        )
        if not args["brief"]:
            details["replies"] = {key: item for key, item in data["extensions"]["delegation"]["replies"].items() if item["stage"] == args["stage"]}
        return work_item.response(stage=stage, **details)
    report = facts.diagnostics(work_item)
    accepted = [key for key, item in report["assignment_progress"].items() if item["progress"] == "accepted"]
    if not resume and args["brief"]:
        info = {
            "architecture": work_item.stage["architecture"],
            "accepted_count": len(accepted),
            "ready": None,
            "gaps": check["gaps"] if check else [],
        }
    else:
        info = {
            "native": data["extensions"]["native_sync"]["native"], "decisions": data["extensions"]["delegation"]["decisions"], "evidence": data["extensions"]["evidence"]["evidence"],
            "assignments": data["extensions"]["delegation"]["assignments"], "stages": data["stages"], "deliveries": data["extensions"]["delivery"]["deliveries"],
            "main_history": data["extensions"]["delegation"]["main_history"],
        }
        info.update(
            **context(work_item), replies=data["extensions"]["delegation"]["replies"], accepted=sorted(accepted),
            completion=data["extensions"]["evidence"].get("completion"),
            deliver=data["extensions"]["delivery"].get("deliver", []), delivery=data["extensions"]["delivery"].get("delivery"),
        )
        bound = {s for s in report["pending_assignments"].values() if s}
        if resume and (args["live_session"] or args["no_live_sessions"]):
            live = set(args["live_session"] or [])
            info.update(live_sessions=sorted(bound & live), unconfirmed_sessions=sorted(bound - live))
        elif bound:
            info["verify_sessions"] = sorted(bound)
    if check and (args["deliver"] or args["delivery"]):
        info.update(check)
    signed = data["extensions"]["delivery"].get("delivery_ids", [])
    if signed:
        from . import delivery

        receipts = {key: data["extensions"]["delivery"]["deliveries"][key] for key in signed}
        if not resume and args["brief"] and not (args["deliver"] or args["delivery"]):
            info["delivery_ids"] = signed
            batches = {
                key: {
                    "directory": receipt["directory"],
                    "files": {
                        ref: {"path": item["path"], "digest": item["digest"]} for ref, item in receipt["files"].items()
                    },
                }
                for key, receipt in receipts.items()
            }
            if len(signed) == 1:
                receipt = batches[signed[0]]
                info["delivery"] = signed[0]
                info["delivery_dir"] = receipt["directory"]
                info["delivered_files"] = receipt["files"]
            else:
                info["delivery_batches"] = batches
        elif resume or not args["brief"]:
            info["delivery_ids"] = signed
        info["delivery_issues"] = [
            issue for receipt in receipts.values() for issue in delivery.verify(work_item, receipt)
        ]
        if work_item.artifacts.stale(data["extensions"]["delivery"]["deliver"]):
            info["delivery_issues"].append("delivery sources are stale")
    return work_item.response(**report, **info)


def manage(work_item, args):
    cmd, data = args["command"], work_item.data
    data["extensions"]["delegation"]["decisions"].append(
        {
            "action": cmd,
            "reason": nonempty(args["reason"]),
            "stage": work_item.stage["id"],
            "revision": work_item.base_revision + 1,
            "actor": work_item.actor["id"],
        }
    )
    if cmd == "block":
        data["status"] = "blocked"
    elif cmd == "cancel":
        report = facts.diagnostics(work_item)
        pending = report["pending_assignments"] or report["pending_deliveries"]
        data["status"] = "cancelling" if pending else "cancelled"
    work_item.changed(data["status"] if cmd != "decide" else "decision", reason=args["reason"])
    return work_item.response(**facts.diagnostics(work_item))


def native(work_item, args):
    action = args["command"].partition(":")[2]
    data = work_item.data
    if work_item.assignment:
        raise ValueError("main session only")
    if action == "bind":
        if data["extensions"]["native_sync"]["native"] and data["extensions"]["native_sync"]["native"] != args["id"]:
            raise ValueError("native ID already bound")
        if not data["extensions"]["native_sync"]["native"]:
            data["extensions"]["native_sync"]["native"] = nonempty(args["id"])
            work_item.changed("native-bound")
        return work_item.response(native=data["extensions"]["native_sync"]["native"])
    if action == "complete" and (
        not data["extensions"]["native_sync"]["native"] or data["status"] != "complete" or args["id"] != data["extensions"]["native_sync"]["native"]
    ):
        raise ValueError("finish the work item and verify its native ID before syncing")
    if action == "create":
        if data["extensions"]["native_sync"]["native"]:
            raise ValueError("native ID already bound")
    return work_item.response(operation={"action": action, "objective": data["extensions"]["delegation"]["outcome"]})
