"""The coordinator can register originals and accept work, but cannot produce deliverables."""
from trellis.architecture import Driver
from trellis.architectures.receipts import receipt_gaps


class Implementation(Driver):
    def authorize(self, action, actor, goal, details):
        if action == "delegate" and details.get("identity") == "reviewer" and details.get("output_dir"):
            raise ValueError("independent reviewer is read-only")

    def gaps(self, goal, accepted, deliver):
        gaps = receipt_gaps(goal, accepted, deliver)
        members = {key for key in accepted if goal["assignments"][key]["identity"] == "member"}
        if not deliver and any(artifact["actor"] in members for artifact in goal["artifacts"].values()):
            gaps.append("select the final member artifact with --deliver")
        for ref in deliver:
            if goal["artifacts"].get(ref, {}).get("actor") not in members:
                gaps.append(f"{ref}: deliverable must be produced by an accepted member")
        return gaps
