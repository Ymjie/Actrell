"""Only accepted implementers in the current stage may supply deliverables."""

from ..receipts import TeamDriver


class Implementation(TeamDriver):
    def gaps(self, phase, members, deliver):
        gaps = super().gaps(phase, members, deliver)
        if phase == "exit":
            return gaps
        if not deliver and any(item.actor in members for item in self.kernel.artifacts.values()):
            gaps.append("select the final member artifact with --deliver")
        for ref in deliver:
            item = self.kernel.artifacts.get(ref)
            if not item or item.actor not in members:
                gaps.append(f"{ref}: use an accepted member output from this stage")
        return gaps
