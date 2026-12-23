"""Completion rules shared by architectures that separate implementation and review."""


def receipt_gaps(goal, accepted, deliver):
    gaps = []
    receipts = [goal["assignments"][key] for key in accepted]
    if "delegation" in goal["features"] and not any(a["identity"] == "member" for a in receipts):
        gaps.append("delegation needs a current accepted member receipt")
    if "independent-review" in goal["features"]:
        reviews = [a for a in receipts if a["identity"] == "reviewer"]
        checked = {key for review in reviews for key in review["inputs"]}
        if not reviews or set(deliver) - checked:
            gaps.append("independent-review needs a current accepted reviewer receipt")
    return gaps
