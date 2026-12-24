"""Evidence actions and completion checks."""

from . import view
from ...kernel.contracts import Plan
from ...kernel.capabilities import Capability
from ...kernel.schema import ActionSpec, Field, Access
from ...kernel.errors import InvalidState
from ..assembly.batch import normalize_rows
from ..assembly.fields import REQUIRED, SELECTION, normalize_selection
from . import acceptance, facts


def check_evidence(work, action):
    if not work.criteria and "provenance" not in work.uses:
        raise InvalidState("text evidence requires an acceptance criterion")


def selection_plan(work, params):
    selection = acceptance.final_selection(work, params["deliver"], params["delivery"])
    return Plan({"deliver": selection.deliver, "delivery": selection.delivery_ids}, selection)


def finish(work_item, call):
    check = acceptance.evaluate(work_item, call.context)
    if check["ready"]:
        work_item.data["status"] = "complete"
        work_item.ext("evidence")["completion"] = check.copy()
        work_item.ext("delivery").update(
            deliver=check["deliver"], delivery=check["delivery"], delivery_ids=check["delivery_ids"],
        )
        work_item.stage.update(status="complete", sealed_revision=work_item.base_revision + 1)
        work_item.changed("completed", selection=check)
    return work_item.response(**check)


def normalize(work, action, rows):
    from . import registration

    return normalize_rows(work, action, rows, registration.normalize)


def register(work, args):
    from . import registration

    return registration.register(work, args)


def replay(work, call, result):
    items = result.get("results") or [result["evidence"]]
    result["valid"] = all(not facts.evidence_issue(work, item) for item in items)
    return result


EVIDENCE = Capability(
    "evidence",
    project=view.project,
    queries={
        "evidence_issue": view.issue, "valid_evidence": lambda work, key: view.issue(work, key) is None,
        "accepted_refs": facts.accepted_refs, "accepted_receipt": facts.accepted_receipt,
    },
    actions={
        "evidence": ActionSpec("write", register, {
            "criterion": Field(positional=True), "basis": REQUIRED,
            "refs": Field(repeat=True, use="provenance", item_name="ref"), "receipt": Field(),
        }, description="register supporting evidence", batch=True, normalize_rows=normalize, replay=replay,
            access=Access(use="evidence", guard=check_evidence)),
        "finish": ActionSpec("write", finish, SELECTION, description="check acceptance and complete the work item",
                             access=Access(primary=True), validate=normalize_selection, operations_first=True, plan=selection_plan),
    },
    initial=lambda start: {"criteria": start.criteria, "evidence": []},
)
