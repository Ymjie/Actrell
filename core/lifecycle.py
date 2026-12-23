"""Stage boundaries, preflight, progress and host reconciliation."""

from __future__ import annotations

from . import delivery
from .state import distinct, driver_assignment, new_stage, nonempty


def transition(goal, args):
    if goal.assignment:
        raise ValueError("transition requires the main session")
    payload = {
        "name": nonempty(args.name),
        "architecture": args.architecture,
        "by": args.by or "model",
        "reason": nonempty(args.reason),
        "carry": args.carry,
        "require": args.require,
        "stage_require": args.stage_require,
    }
    previous = goal.replay(args.request_id, "transition", payload)
    if previous:
        return goal.response(
            **previous["result"],
            reused=True,
            committed_revision=previous["revision"],
            stale=goal.artifacts.stale(args.carry),
        )
    goal.authorize("transition", **payload)
    data, origin = goal.data, goal.stage
    report = goal.diagnostics()
    gaps = list(report["issues"])
    if report["pending_deliveries"]:
        gaps.append("close pending deliveries before switching stages")
    for ref in args.carry:
        try:
            goal.artifacts.require(ref)
        except ValueError as error:
            gaps.append(str(error))
    decision = goal.acceptance("exit", args.carry, goal.accepted(), report["pending_assignments"])
    gaps.extend(decision["gaps"])
    requirements = distinct([*data["requirements"], *args.require])
    if any(stage["name"] == payload["name"] for stage in data["stages"].values()):
        gaps.append("choose a new stage name")
    try:
        target = goal.store.load_model(args.architecture)
        stage = new_stage(
            target,
            payload["by"],
            payload["name"],
            payload["reason"],
            len(data["stages"]) + 1,
            requirements,
            distinct(args.carry),
            args.stage_require,
        )
        target.require(goal.host, stage["features"])
    except (OSError, ValueError) as error:
        gaps.append(str(error))
    result = {
        "ready": not gaps,
        "gaps": gaps,
        "from_stage": origin["id"],
        "architecture": args.architecture,
        "carry": args.carry,
        "close_assignments": decision["close"],
    }
    if gaps or args.check:
        return goal.response(**result)
    goal.close_assignments(decision["close"])
    origin.update(status="sealed", sealed_revision=data["revision"] + 1, carry=distinct(args.carry))
    data["stages"][stage["id"]] = stage
    data.update(current_stage=stage["id"], requirements=requirements)
    data["host_features"] = sorted(goal.host.supported)
    data["recovery_actions"] = list(goal.host.recovery_actions)
    goal.attach(stage, target)
    goal.changed("activated", previous=origin["id"])
    result.update(to_stage=stage["id"], required_features=stage["features"])
    goal.remember(args.request_id, "transition", payload, result)
    return goal.response(**result, reused=False)


def preflight(goal, args, *, report=None, accepted=None):
    refs = list(args.deliver)
    selected = list(args.delivery)
    recorded = goal.data["deliveries"]
    if selected:
        if len(selected) != len(set(selected)) or len(refs) != len(set(refs)):
            raise ValueError("duplicate delivery receipt or version")
        if set(selected) - recorded.keys():
            raise ValueError("unknown delivery request")
        entries = [ref for key in selected for ref in recorded[key]["files"]]
        if len(set(entries)) != len(entries):
            raise ValueError("duplicate version across delivery receipts")
        if refs and set(refs) != set(entries):
            raise ValueError("delivery versions disagree with receipt")
        refs = list(entries)
    goal.authorize("finish", deliver=refs)
    if report is None:
        report = goal.diagnostics()
    if accepted is None:
        accepted = goal.accepted()
    if goal.data["delivery_dir"] or selected:
        if not selected:
            implicit = next(
                (
                    key
                    for key, item in reversed(recorded.items())
                    if item["status"] == "signed" and set(item["files"]) == set(refs)
                ),
                None,
            )
            selected = [implicit] if implicit else []
    decision = goal.acceptance("finish", refs, accepted, report["pending_assignments"], selected)
    content = goal.content_gaps(refs, report=report, accepted=accepted, decision=decision)
    gaps = content.copy()
    if goal.data["delivery_dir"] or selected:
        if not selected or any(recorded[key]["status"] != "signed" for key in selected):
            gaps.append("use deliver to obtain a signed delivery receipt")
        else:
            for key in selected:
                gaps.extend(delivery.verify(goal, recorded[key]))
    return {
        "ready": not gaps, "content_ready": not content, "gaps": gaps, "deliver": refs,
        "delivery": selected[0] if len(selected) == 1 else None, "delivery_ids": selected,
        "close_assignments": decision["close"], "acceptance_receipts": decision["receipts"],
        "acceptance_evidence": decision["evidence"], "acceptance_versions": decision["versions"],
    }


def finish(goal, args):
    previous = goal.data.get("completion")
    if not goal.assignment and not args.check and args.request_id and previous and args.request_id == previous["id"]:
        if finish_selection(args) != previous["selection"]:
            raise ValueError("conflicting finish request ID")
        return goal.response(**previous["result"], reused=True, committed_revision=previous["revision"])
    goal.check_revision()
    check = preflight(goal, args)
    if check["ready"] and not args.check:
        goal.close_assignments(check["close_assignments"])
        goal.data.update(status="complete", deliver=check["deliver"], delivery=check["delivery"], delivery_ids=check["delivery_ids"])
        goal.stage.update(status="complete", sealed_revision=goal.base_revision + 1)
        goal.changed("completed", deliver=check["deliver"])
        if args.request_id:
            goal.data["completion"] = {
                "id": args.request_id, "selection": finish_selection(args), "result": check,
                "revision": goal.data["revision"],
            }
    return goal.response(**check)


def finish_selection(args):
    return {"deliver": args.deliver, "delivery": args.delivery}


def resume_pending(goal):
    store = goal.store
    goal.check_revision()
    if goal.data["status"] == "blocked" and not goal.diagnostics()["issues"]:
        goal.authorize("resume")
        goal.data["status"] = "active"
        goal.changed("resumed")
        store.commit(goal)
        store.revision = None
        goal = store.load()
    pending = [k for k, d in goal.data["deliveries"].items() if d["status"] == "pending"]
    if pending:
        goal.authorize("resume")
        for key in pending:
            delivery.recover(store, key)
        store.revision = None
        goal = store.load()
    return goal


def status(goal, args):
    if goal.assignment:
        if args.command == "status" and args.brief and not args.delivery and not args.deliver:
            return goal.response(**goal.context(brief=True))
        raise ValueError("use context or status --brief for this assignment")
    data = goal.data
    resume = args.command == "resume"
    if not resume and args.stage:
        if args.delivery or args.deliver:
            raise ValueError("delivery preflight uses the current stage")
        stage = data["stages"][args.stage]
        details = (
            {}
            if args.brief
            else {k: [item for item in data[k] if item["stage"] == args.stage] for k in ("evidence", "decisions")}
        )
        return goal.response(stage=stage, **details)
    if resume and data["status"] not in ("complete", "cancelled"):
        goal.authorize("resume")
        if goal.observation != data["main_history"][-1] and goal.observation:
            data["main_history"].append(goal.observation)
            goal.changed("resumed")
        if args.live_session or args.no_live_sessions:
            live = set(args.live_session or [])
            for item in data["assignments"].values():
                if item["status"] == "bound":
                    verification = "reported-live" if item["session_id"] in live else "unconfirmed"
                    if item.get("verification") != verification:
                        item["verification"] = verification
                        goal.changed("session-observed")
    report = goal.diagnostics()
    accepted = goal.accepted()
    if not resume and args.brief:
        info = {
            "architecture": goal.stage["architecture"],
            "accepted_count": len(accepted),
            "ready": None,
            "gaps": goal.content_gaps([], report=report, accepted=accepted)
            if data["status"] == "active" and not (args.deliver or args.delivery)
            else report["issues"],
        }
    else:
        info = {
            k: data[k]
            for k in ("native", "decisions", "evidence", "assignments", "stages", "deliveries", "main_history")
        }
        info.update(
            **goal.context(), accepted=sorted(accepted), deliver=data.get("deliver", []), delivery=data.get("delivery")
        )
        bound = {s for s in report["pending_assignments"].values() if s}
        if resume and (args.live_session or args.no_live_sessions):
            live = set(args.live_session or [])
            info.update(live_sessions=sorted(bound & live), unconfirmed_sessions=sorted(bound - live))
        elif bound:
            info["verify_sessions"] = sorted(bound)
    if not resume and (args.deliver or args.delivery):
        info.update(preflight(goal, args, report=report, accepted=accepted))
    signed = data.get("delivery_ids", [data["delivery"]] if data.get("delivery") else [])
    if signed:
        receipts = {key: data["deliveries"][key] for key in signed}
        if not resume and args.brief and not (args.deliver or args.delivery):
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
        elif resume or not args.brief:
            info["delivery_ids"] = signed
        info["delivery_issues"] = [issue for receipt in receipts.values() for issue in delivery.verify(goal, receipt)]
        if goal.artifacts.stale(data["deliver"]):
            info["delivery_issues"].append("delivery sources are stale")
    return goal.response(**report, **info)


def manage(goal, args):
    cmd, data = args.command, goal.data
    goal.authorize("cancel" if cmd == "cancel" else "manage")
    data["decisions"].append(
        {
            "action": cmd,
            "reason": nonempty(args.reason),
            "stage": goal.stage["id"],
            "revision": data["revision"] + 1,
            "actor": goal.actor["id"],
        }
    )
    if cmd == "block":
        data["status"] = "blocked"
    elif cmd == "cancel":
        report = goal.diagnostics()
        pending = report["pending_assignments"] or report["pending_deliveries"]
        data["status"] = "cancelling" if pending else "cancelled"
    goal.changed(data["status"] if cmd != "decide" else "decision")
    return goal.response(**goal.diagnostics())


def native(goal, args):
    data = goal.data
    if goal.assignment:
        raise ValueError("main session only")
    if args.action == "bind":
        goal.authorize("manage")
        if data["native"] and data["native"] != args.id:
            raise ValueError("goal already bound")
        if not data["native"]:
            data["native"] = nonempty(args.id)
            goal.changed("native-bound")
        return goal.response(native=data["native"])
    if args.action == "complete" and (
        not data["native"] or data["status"] != "complete" or args.id != data["native"]
    ):
        raise ValueError("finish and verify native goal identity before syncing")
    if args.action == "create":
        goal.authorize("manage")
        if data["native"]:
            raise ValueError("goal already bound")
    return goal.response(operation={"action": args.action, "objective": data["outcome"]})


def coordinate(goal, command, arguments, selected=None):
    inspect = selected is not None or goal.data["status"] != "active"
    if selected:
        goal.attach(goal.data["stages"][selected])
    driver = goal.policy_driver()
    permission = "workspace" if command == "work" else "command"
    if inspect:
        goal.architecture.authorize(permission, goal.actor.copy(), driver.goal, read_only=True)
    else:
        goal.authorize(permission)
    values = arguments[1:] if arguments[:1] == ["--"] else arguments
    if command == "work":
        result = driver.workspace(goal.actor.copy(), driver.goal, values)
    else:
        handlers = driver.commands()
        if not values or values[0] not in handlers:
            raise ValueError(f"choose coord command from {sorted(handlers)}")
        result = handlers[values[0]](values[1:])
        if isinstance(result, int) and result:
            raise ValueError("architecture command failed")
    if driver.state != goal.previous_state:
        if inspect:
            raise ValueError("stage inspection is read-only")
        for request in goal.data["assignments"].values():
            if request["instance_id"] != goal.stage["instance_id"] or request["status"] != "bound":
                continue
            refs = driver.additional_inputs(driver_assignment(request, goal.architecture.api))
            if refs:
                if request["parent"] != goal.actor["id"]:
                    raise ValueError("additional inputs require the assigning parent")
                for ref in refs:
                    request["inputs"][ref] = goal.artifacts.require(ref)["path"]
        goal.changed(command, action=values[0])
    if isinstance(result, int):
        return result
    return goal.response(stage=goal.stage["id"], **{command: result})
