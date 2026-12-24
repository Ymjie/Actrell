"""Keep the dependency graph independent of the assignment tree."""

from trellis.capabilities.architectures import Decision, Driver, Operation


BRANCHES = ("left", "right")


def tasks(view):
    return {item.task_key: item for item in view.ext("delegation").assignments.values() if item.stage_id == view.stage_id}


def outputs(view, current):
    return {
        name: ref for name, item in current.items() for ref in view.query("evidence", "accepted_refs", item.id)
        if ref.partition("@")[0] == name
    }


def ready(view, current):
    refs = outputs(view, current)
    return tuple(refs[key] for key in BRANCHES if key in refs)


class Implementation(Driver):
    def guidance(self, view):
        if view.identity == "main":
            return {}
        member = view.ext("delegation").assignments[view.actor_id]
        if member.task_key == "merge":
            refs = ready(view, tasks(view))
            if len(refs) != len(BRANCHES) or refs != view.state.get("joined"):
                return {"actions": [], "wait": "Waiting for both accepted branches"}
        return {"steps": [f"Publish {member.task_key} using the assigned sources"]}

    def decide(self, view, request):
        current = tasks(view)
        if request.action == "delegate":
            key = request.params["task_key"]
            if key not in (*BRANCHES, "merge"):
                return Decision(denial="unknown pipeline task")
            if key in current and current[key].status in ("prepared", "bound"):
                return Decision(denial="task already in progress")
            if key == "merge" and request.params["input"]:
                return Decision(denial="assign merge inputs through join")
        if request.action == "coord:join":
            target = current.get("merge")
            refs = ready(view, current)
            if not target or target.status != "bound" or len(refs) != len(BRANCHES):
                return Decision(denial="bind merge and accept both current branches")
            return Decision({"refs": refs}, (Operation("provenance", "grant-inputs", {"assignment_id": target.id, "refs": refs}),))
        if request.action == "publish":
            member = view.ext("delegation").assignments[view.actor_id]
            if self.guidance(view).get("wait"):
                return Decision(denial="join required")
            for row in request.params["rows"]:
                if row["name"] != member.task_key or set(row["sources"]) != set(member.inputs):
                    return Decision(denial="publish the assigned task with all its sources")
        return Decision()

    def observe(self, view, changes):
        for change in changes:
            if change.event == "coord" and change.details["action"] == "coord:join":
                return {"joined": change.details["result"]["refs"]}
        return view.state

    def acceptance(self, view, selection):
        current = tasks(view)
        refs = outputs(view, current)
        if any(key not in refs for key in (*BRANCHES, "merge")):
            return {"gaps": ["need a current merged result"]}
        sources = set(view.ext("provenance").artifacts[refs["merge"]].sources)
        if sources != set(ready(view, current)) or selection.deliver != (refs["merge"],):
            return {"gaps": ["select the merge of both current branches"]}
        return {"versions": list(refs.values()), "receipts": [item.id for item in current.values()]}
