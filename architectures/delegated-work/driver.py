"""Only accepted implementers in the current stage may supply deliverables."""

from ..policies.review import TeamDriver


class Implementation(TeamDriver):
    def acceptance(self, view, selection):
        result = super().acceptance(view, selection)
        if selection.phase == "exit":
            return result
        members = {key for key in result["receipts"] if view.assignments[key].identity == "member"}
        if not selection.deliver and any(view.accepted_refs(key) for key in members):
            result["gaps"].append("select the final member artifact for delivery")
        for ref in selection.deliver:
            item = view.artifacts.get(ref)
            if not item or item.actor not in members or ref not in view.accepted_refs(item.actor):
                result["gaps"].append(f"{ref}: use an accepted member output from this stage")
        return result
