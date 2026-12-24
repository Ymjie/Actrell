"""Stage boundaries, preflight, progress and host reconciliation."""

from __future__ import annotations

from . import delivery
from .policy import assignment_view
from .state import distinct, new_stage, nonempty


def transition(work_item, args):
    if work_item.assignment:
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
    previous = work_item.replay(args.request_id, "transition", payload)
    if previous:
        return work_item.response(
            **previous["result"],
            reused=True,
            committed_revision=previous["revision"],
            stale=work_item.artifacts.stale(args.carry),
        )
    work_item.authorize("transition", **payload)
    data, origin = work_item.data, work_item.stage
    report = work_item.diagnostics()
    gaps = list(report["issues"])
    if report["pending_deliveries"]:
        gaps.append("close pending deliveries before switching stages")
    for ref in args.carry:
        try:
            work_item.artifacts.require(ref)
        except ValueError as error:
            gaps.append(str(error))
    decision = work_item.acceptance("exit", args.carry, work_item.accepted(), report["pending_assignments"])
    gaps.extend(decision["gaps"])
    requirements = distinct([*data["requirements"], *args.require])
    if any(stage["name"] == payload["name"] for stage in data["stages"].values()):
        gaps.append("choose a new stage name")
    try:
        target = work_item.store.load_model(args.architecture)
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
        target.require(work_item.host, stage["features"])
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
        return work_item.response(**result)
    work_item.close_assignments(decision["close"])
    origin.update(status="sealed", sealed_revision=data["revision"] + 1, carry=distinct(args.carry))
    data["stages"][stage["id"]] = stage
    data.update(current_stage=stage["id"], requirements=requirements)
    data["host_features"] = sorted(work_item.host.supported)
    data["recovery_actions"] = list(work_item.host.recovery_actions)
    work_item.attach(stage, target)
    work_item.changed("activated", previous=origin["id"])
    result.update(to_stage=stage["id"], required_features=stage["features"])
    work_item.remember(args.request_id, "transition", payload, result)
    return work_item.response(**result, reused=False)


def preflight(work_item, args, *, report=None, accepted=None):
    refs = list(args.deliver)
    selected = list(args.delivery)
    recorded = work_item.data["deliveries"]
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
    work_item.authorize("finish", deliver=refs)
    if report is None:
        report = work_item.diagnostics()
    if accepted is None:
        accepted = work_item.accepted()
    if work_item.data["delivery_dir"] or selected:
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
    decision = work_item.acceptance("finish", refs, accepted, report["pending_assignments"], selected)
    content = work_item.content_gaps(refs, report=report, accepted=accepted, decision=decision)
    gaps = content.copy()
    if work_item.data["delivery_dir"] or selected:
        if not selected or any(recorded[key]["status"] != "signed" for key in selected):
            gaps.append("use deliver to obtain a signed delivery receipt")
        else:
            for key in selected:
                gaps.extend(delivery.verify(work_item, recorded[key]))
    return {
        "ready": not gaps, "content_ready": not content, "gaps": gaps, "deliver": refs,
        "delivery": selected[0] if len(selected) == 1 else None, "delivery_ids": selected,
        "close_assignments": decision["close"], "acceptance_receipts": decision["receipts"],
        "acceptance_evidence": decision["evidence"], "acceptance_versions": decision["versions"],
    }


def finish(work_item, args):
    previous = work_item.data.get("completion")
    if not work_item.assignment and not args.check and args.request_id and previous and args.request_id == previous["id"]:
        if finish_selection(args) != previous["selection"]:
            raise ValueError("conflicting finish request ID")
        return work_item.response(**previous["result"], reused=True, committed_revision=previous["revision"])
    work_item.check_revision()
    check = preflight(work_item, args)
    if check["ready"] and not args.check:
        work_item.close_assignments(check["close_assignments"])
        work_item.data.update(
            status="complete", deliver=check["deliver"], delivery=check["delivery"], delivery_ids=check["delivery_ids"],
        )
        work_item.stage.update(status="complete", sealed_revision=work_item.base_revision + 1)
        work_item.changed("completed", deliver=check["deliver"])
        if args.request_id:
            work_item.data["completion"] = {
                "id": args.request_id, "selection": finish_selection(args), "result": check,
                "revision": work_item.data["revision"],
            }
    return work_item.response(**check)


def finish_selection(args):
    return {"deliver": args.deliver, "delivery": args.delivery}


def resume_pending(work_item):
    store = work_item.store
    work_item.check_revision()
    if work_item.data["status"] == "blocked" and not work_item.diagnostics()["issues"]:
        work_item.authorize("resume")
        work_item.data["status"] = "active"
        work_item.changed("resumed")
        store.commit(work_item)
        store.revision = None
        work_item = store.load()
    pending = [k for k, d in work_item.data["deliveries"].items() if d["status"] == "pending"]
    if pending:
        work_item.authorize("resume")
        for key in pending:
            delivery.recover(store, key)
        store.revision = None
        work_item = store.load()
    return work_item


def status(work_item, args):
    if work_item.assignment:
        if args.command == "status" and args.brief and not args.delivery and not args.deliver:
            return work_item.response(**work_item.context(brief=True))
        raise ValueError("use context or status --brief for this assignment")
    data = work_item.data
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
        return work_item.response(stage=stage, **details)
    if resume and data["status"] not in ("complete", "cancelled"):
        work_item.authorize("resume")
        if work_item.observation != data["main_history"][-1] and work_item.observation:
            data["main_history"].append(work_item.observation)
            work_item.changed("resumed")
        if args.live_session or args.no_live_sessions:
            live = set(args.live_session or [])
            for item in data["assignments"].values():
                if item["status"] == "bound":
                    verification = "reported-live" if item["session_id"] in live else "unconfirmed"
                    if item.get("verification") != verification:
                        item["verification"] = verification
                        work_item.changed("session-observed")
    report = work_item.diagnostics()
    accepted = work_item.accepted()
    if not resume and args.brief:
        info = {
            "architecture": work_item.stage["architecture"],
            "accepted_count": len(accepted),
            "ready": None,
            "gaps": work_item.content_gaps([], report=report, accepted=accepted)
            if data["status"] == "active" and not (args.deliver or args.delivery)
            else report["issues"],
        }
    else:
        info = {
            k: data[k]
            for k in ("native", "decisions", "evidence", "assignments", "stages", "deliveries", "main_history")
        }
        info.update(
            **work_item.context(), accepted=sorted(accepted),
            deliver=data.get("deliver", []), delivery=data.get("delivery"),
        )
        bound = {s for s in report["pending_assignments"].values() if s}
        if resume and (args.live_session or args.no_live_sessions):
            live = set(args.live_session or [])
            info.update(live_sessions=sorted(bound & live), unconfirmed_sessions=sorted(bound - live))
        elif bound:
            info["verify_sessions"] = sorted(bound)
    if not resume and (args.deliver or args.delivery):
        info.update(preflight(work_item, args, report=report, accepted=accepted))
    signed = data.get("delivery_ids", [])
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
        info["delivery_issues"] = [
            issue for receipt in receipts.values() for issue in delivery.verify(work_item, receipt)
        ]
        if work_item.artifacts.stale(data["deliver"]):
            info["delivery_issues"].append("delivery sources are stale")
    return work_item.response(**report, **info)


def manage(work_item, args):
    cmd, data = args.command, work_item.data
    work_item.authorize("cancel" if cmd == "cancel" else "manage")
    data["decisions"].append(
        {
            "action": cmd,
            "reason": nonempty(args.reason),
            "stage": work_item.stage["id"],
            "revision": data["revision"] + 1,
            "actor": work_item.actor["id"],
        }
    )
    if cmd == "block":
        data["status"] = "blocked"
    elif cmd == "cancel":
        report = work_item.diagnostics()
        pending = report["pending_assignments"] or report["pending_deliveries"]
        data["status"] = "cancelling" if pending else "cancelled"
    work_item.changed(data["status"] if cmd != "decide" else "decision")
    return work_item.response(**work_item.diagnostics())


def native(work_item, args):
    data = work_item.data
    if work_item.assignment:
        raise ValueError("main session only")
    if args.action == "bind":
        work_item.authorize("manage")
        if data["native"] and data["native"] != args.id:
            raise ValueError("native ID already bound")
        if not data["native"]:
            data["native"] = nonempty(args.id)
            work_item.changed("native-bound")
        return work_item.response(native=data["native"])
    if args.action == "complete" and (
        not data["native"] or data["status"] != "complete" or args.id != data["native"]
    ):
        raise ValueError("finish the work item and verify its native ID before syncing")
    if args.action == "create":
        work_item.authorize("manage")
        if data["native"]:
            raise ValueError("native ID already bound")
    return work_item.response(operation={"action": args.action, "objective": data["outcome"]})


def coordinate(work_item, command, arguments, selected=None):
    inspect = selected is not None or work_item.data["status"] != "active"
    if selected:
        work_item.attach(work_item.data["stages"][selected])
    permission = "workspace" if command == "work" else "command"
    if inspect:
        work_item.check_permission(permission, read_only=True)
    else:
        work_item.authorize(permission)
    driver = work_item.policy_driver()
    values = arguments[1:] if arguments[:1] == ["--"] else arguments
    if command == "work":
        result = driver.workspace(values)
    else:
        handlers = driver.commands()
        if not values or values[0] not in handlers:
            raise ValueError(f"choose coord command from {sorted(handlers)}")
        result = handlers[values[0]](values[1:])
        if isinstance(result, int) and result:
            raise ValueError("architecture command failed")
    if driver.state != work_item.previous_state:
        if inspect:
            raise ValueError("stage inspection is read-only")
        for request in work_item.data["assignments"].values():
            if request["instance_id"] != work_item.stage["instance_id"] or request["status"] != "bound":
                continue
            refs = driver.additional_inputs(assignment_view(request))
            if refs:
                if request["parent"] != work_item.actor["id"]:
                    raise ValueError("additional inputs require the assigning parent")
                for ref in refs:
                    request["inputs"][ref] = work_item.artifacts.require(ref)["path"]
        work_item.changed(command, action=values[0])
    if isinstance(result, int):
        return result
    return work_item.response(stage=work_item.stage["id"], **{command: result})
