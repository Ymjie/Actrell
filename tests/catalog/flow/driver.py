"""Small independent test policies using only the public API."""

from trellis.capabilities.architectures import Decision, Driver, Operation


def remaining(view):
    limit = view.settings.get("max_members")
    if limit is None:
        return None
    return limit - sum(a.status in ("prepared", "bound") for a in view.ext("delegation").assignments.values())


def has_opinion(view, actor):
    return any(reply.assignment_id == actor and not reply.late for reply in view.ext("delegation").replies.values())


class Implementation(Driver):
    def guidance(self, view):
        if view.settings.get("phased_review") and view.identity == "member":
            if not has_opinion(view, view.actor_id):
                return {"actions": [], "steps": ["Read the original"], "reply": "Report your initial judgment"}
            if len(view.ext("delegation").assignments[view.actor_id].inputs) == 1:
                return {"actions": [], "wait": "Waiting for the draft"}
            return {"actions": ["coord:vote"], "steps": ["Check the draft against your judgment"]}
        result = {"limits": {"project_slots": remaining(view)}}
        if view.identity == "member" and not view.settings.get("member_delegation"):
            result.update(actions=["publish", "coord:vote", "coord:claim"], reply="Report your result")
        if remaining(view) == 0:
            candidates = result.get("actions", view.permissions)
            result.update(actions=sorted(set(candidates) - {"delegate"}), wait="at capacity")
        return result

    def decide(self, view, request):
        action, params = request.action, request.params
        if view.settings.get("phased_review"):
            if action == "coord:grant" and not has_opinion(view, params["assignment"]):
                return Decision(denial="record the initial judgment first")
            if action == "coord:vote" and action not in self.guidance(view).get("actions", ()):
                return Decision(denial="not yet ready to vote")
        if action == "deliver" and view.settings.get("forbidden_close"):
            key = next(iter(view.ext("delegation").assignments))
            return Decision(operations=(Operation("delegation", "close-assignment", {"assignment_id": key, "reason": "invalid"}),))
        if action == "delegate":
            if view.identity == "member" and not view.settings.get("member_delegation"):
                return Decision(denial="direct assignment only")
            if remaining(view) == 0:
                return Decision(denial="at capacity")
        if action == "coord:join":
            inputs = {}
            for item in view.ext("delegation").assignments.values():
                if item.task_key in params["keys"] and view.query("evidence", "accepted_refs", item.id):
                    inputs[item.task_key] = view.query("evidence", "accepted_refs", item.id)
            missing = set(params["keys"]) - inputs.keys()
            if missing:
                return Decision(denial=f"missing: {sorted(missing)}")
            return Decision(inputs)
        if action == "coord:inspect":
            return Decision(view.state)
        if action == "coord:bad":
            return Decision(operations=(Operation("delegation", "close-assignment", {"assignment_id": "forbidden", "reason": "from read"}),))
        if action == "coord:grant":
            op = Operation("provenance", "grant-inputs", {"assignment_id": params["assignment"], "refs": params["input"]})
            return Decision({"record": params["record"]}, (op,))
        if action == "coord:choose":
            if not view.query("evidence", "accepted_receipt", params["winner"]):
                return Decision(denial="accept winner first")
            return Decision(params, tuple(
                Operation("delegation", "close-assignment", {"assignment_id": a.id, "reason": "candidate selected"}) for a in view.ext("delegation").assignments.values()
                if a.stage_id == view.stage_id and a.status in ("bound", "prepared")
            ))
        if action == "coord:claim" and params["task"] in view.state.get("claims", {}):
            return Decision(denial="already claimed")
        return Decision(params if action.startswith("coord:") else {})

    def observe(self, view, changes):
        state = dict(view.state)
        for change in changes:
            details = change.details
            if change.event in ("activated", "sealed"):
                state["phase"] = change.event
            if change.event in ("publish", "add-input"):
                state["versions"] = [*state.get("versions", ()), details["ref"]]
            if change.event != "coord":
                continue
            action, result = details["action"], details["result"]
            if action == "coord:join":
                state["joined"] = result
            if action == "coord:note":
                state["notes"] = [*state.get("notes", ()), result["text"]]
            if action == "coord:grant" and result["record"]:
                if view.settings.get("fail_observe"):
                    raise ValueError("reject combined changes")
                state["grants"] = state.get("grants", 0) + 1
            if action == "coord:choose":
                state["winner"] = result["winner"]
            if action == "coord:select":
                state["ids"] = result["ids"]
            if action == "coord:claim":
                state["claims"] = {**state.get("claims", {}), result["task"]: view.actor_id}
            if action == "coord:vote":
                votes = {**state.get("votes", {}), view.actor_id: result["choice"]}
                if len(votes) == 2:
                    state["rounds"] = [*state.get("rounds", ()), votes]
                    votes = {}
                state["votes"] = votes
        return state

    def acceptance(self, view, selection):
        if view.settings.get("support"):
            return {"versions": [view.settings["support"]]}
        if "ids" in view.state:
            return {"evidence": view.state["ids"]}
        if view.settings.get("latest") and view.ext("evidence").evidence:
            return {"evidence": [view.ext("evidence").evidence[-1].evidence_id]}
        return {}
