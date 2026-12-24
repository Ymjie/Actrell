"""Rank exact accepted versions. A selection remains binding while it is valid."""

from trellis.capabilities.architectures import Decision, Driver, Operation


def candidates(view):
    return [item for item in view.ext("delegation").assignments.values() if item.stage_id == view.stage_id]


def eligible(view):
    return {ref: item for item in candidates(view) for ref in view.query("evidence", "accepted_refs", item.id)}


def best(view, entries):
    scores = view.state.get("scores", {})
    ranked = sorted(entries.keys() & scores.keys(), key=lambda ref: (-scores[ref], entries[ref].task_key))
    if len(ranked) == 3 or (len(ranked) >= 2 and scores[ranked[0]] >= 90):
        return ranked[0]
    return None


class Implementation(Driver):
    def guidance(self, view):
        if view.identity != "main":
            return {}
        actions = set(view.permissions)
        if len(candidates(view)) == 3:
            actions.discard("delegate")
        entries = eligible(view)
        if view.state.get("winner") in entries:
            actions.difference_update(("coord:score", "coord:choose"))
        elif not best(view, entries):
            actions.discard("coord:choose")
        return {"actions": sorted(actions)}

    def decide(self, view, request):
        action, params = request.action, request.params
        if action == "delegate":
            keys = {item.task_key for item in candidates(view)}
            if not params["task_key"] or params["task_key"] in keys or len(keys) >= 3:
                return Decision(denial="assign three distinct candidate keys")
        if action == "handoff" and params["verdict"] == "accepted" and len(params["ref"]) != 1:
            return Decision(denial="accept one version per candidate")
        if not action.startswith("coord:"):
            return Decision()
        entries = eligible(view)
        winner = view.state.get("winner")
        if action == "coord:inspect":
            return Decision({"scores": view.state.get("scores", {}), "winner": winner if winner in entries else None})
        if winner in entries:
            return Decision(denial="already selected")
        if action == "coord:score":
            if params["ref"] not in entries or not 0 <= params["points"] <= 100:
                return Decision(denial="score an accepted candidate from 0 to 100")
            return Decision(params)
        selected = best(view, entries)
        if not selected:
            return Decision(denial="wait for more scored candidates")
        close = tuple(Operation("delegation", "close-assignment", {"assignment_id": item.id, "reason": "winner selected"}) for item in candidates(view)
                      if item.status in ("prepared", "bound"))
        return Decision({"winner": selected}, close)

    def observe(self, view, changes):
        state = dict(view.state)
        for change in changes:
            if change.event == "coord":
                result = change.details["result"]
                if change.details["action"] == "coord:score":
                    state["scores"] = {**state.get("scores", {}), result["ref"]: result["points"]}
                else:
                    state["winner"] = result["winner"]
        return state

    def acceptance(self, view, selection):
        ref = view.state.get("winner")
        item = eligible(view).get(ref)
        if not item or selection.deliver != (ref,):
            return {"gaps": ["select a current winning version"]}
        evidence = [e.evidence_id for e in view.ext("evidence").evidence if e.refs == (ref,) and view.query("evidence", "valid_evidence", e.evidence_id)]
        return {"versions": [ref], "receipts": [item.id], "evidence": evidence}
