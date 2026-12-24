"""Collect notes in private state without any file or evidence policy."""

from trellis.capabilities.architectures import Decision, Driver


class Implementation(Driver):
    def decide(self, view, request):
        if request.action == "coord:inspect":
            return Decision({
                "notes": view.state.get("notes", ()), "uses": sorted(view.uses),
                "versions": list(view.ext("provenance").artifacts), "replies": list(view.ext("delegation").replies),
                "evidence": [item.evidence_id for item in view.ext("evidence").evidence], "deliveries": list(view.ext("delivery").deliveries),
            })
        return Decision()

    def observe(self, view, changes):
        notes = list(view.state.get("notes", ()))
        for change in changes:
            if change.event == "coord" and change.details["action"] == "coord:note":
                notes.append(change.details["params"]["text"])
        return {"notes": notes}

    def acceptance(self, view, selection):
        if not view.state["notes"]:
            return {"gaps": ["record a note first"]}
        return {}
