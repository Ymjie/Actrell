"""Opt-in policies over instance records, shared by discovery and execution."""

from ..kernel.contracts import contract
from ..kernel.errors import issue
from ..kernel.values import canonical
from .definition import TEXT, ensure

REVIEW = contract({"approved": {"type": "boolean"}, "reason": TEXT})


def members(role, inputs):
    value = role.get("participants")
    if isinstance(value, str):
        value = inputs.get(value)
        ensure(isinstance(value, list), "participants", "expected participant array", code="role.members")
    if value is not None:
        ensure(value and all(isinstance(s, str) and s.strip() == s and s for s in value)
               and len(set(value)) == len(value), "participants", "expected distinct nonempty names")
        role["participants"] = value


def review(flow, work, result):
    flow.ledger.move(work, "review")
    ref = result["result_id"]
    proposal = {"kind": "review", "objective": issue("work.review", ref, objective=work["objective"]),
                "materials": [ref], "target": ref, "distinct": work["distinct"], "requirements": work["requirements"],
                "acceptance": work["acceptance"], "review": False, "inputs": {}, "submission": REVIEW}
    if "reviewer" in work:
        proposal["role"] = work["reviewer"]
    return flow.create(proposal)["work_id"]


def decide(flow, work, result):
    target = flow.results[work["target"]]
    original = flow.works[target["work_id"]]
    if result["values"]["approved"]:
        # A replacement can land while the reviewer is working. Recheck all
        # references and the predecessor before adopting this exact version.
        submitted = {k: v for k, v in target["values"].items() if k not in original["bindings"]}
        flow.submission(original, submitted)
        current = flow.state["current"].get(original["kind"], {})
        ensure(current.get(identity(flow, original, target)) == target.get("replaces"), "target",
               "result changed during review", code="review.stale", ref=work["target"])
        flow.adopt(original, target)
    else:
        flow.ledger.move(original, "rejected")
    flow.adopt(work, result)


def identity(flow, work, result):
    key = work["spec"].get("key")
    if key == "$participant":
        return result["author"]
    return result["values"].get(key, work["work_id"])


def assign_version(flow, work, result):
    kind = work["kind"]
    previous = flow.state["current"].get(kind, {}).get(identity(flow, work, result))
    if previous:
        spec = work["spec"]
        ensure(spec["replace"], spec["key"], "duplicate result key")
        result["replaces"] = previous
        result["version"] = flow.results[previous]["version"] + 1


def invalidate_dependents(flow, replaced):
    # Result references always point backwards, so one forward pass suffices.
    stale = {replaced}
    for ref, result in flow.results.items():
        work = flow.works[result["work_id"]]
        # A revision may cite the exact predecessor it supersedes. Other
        # dependents still lose their basis and must be re-evaluated.
        dependencies = set(work.get("references", []))
        dependencies.discard(result.get("replaces"))
        if not stale.isdisjoint(dependencies) and flow.current(ref, {}):
            current = flow.state["current"][work["kind"]]
            del current[identity(flow, work, result)]
            stale.add(ref)


def coverage(flow):
    current = flow.state["current"]
    gaps = [issue("gap.result", kind=kind) for kind in flow.end["requires"] if not current.get(kind)]
    for item in flow.end["covers"]:
        refs = current.get(item["kind"], {}).values()
        covered = {canonical(flow.results[r]["values"][item["field"]]) for r in refs
                   if item["field"] in flow.results[r]["values"]}
        for value in flow.doc["inputs"][item["input"]]:
            if canonical(value) not in covered:
                gaps.append(issue("gap.coverage", value=value, kind=item["kind"], field=item["field"]))
    return gaps
