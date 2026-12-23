"""Only accepted implementers in the current stage may supply deliverables."""

from trellis.architectures.receipts import TeamDriver


class Implementation(TeamDriver):
    def gaps(self, goal, accepted, deliver):
        gaps = super().gaps(goal, accepted, deliver)
        members = self.members(accepted)
        if not deliver and any(item["actor"] in members for item in goal["artifacts"].values()):
            gaps.append("select the final member artifact with --deliver")
        for ref in deliver:
            if goal["artifacts"].get(ref, {}).get("actor") not in members:
                gaps.append(f"{ref}: use an accepted member output from this stage")
        return gaps
