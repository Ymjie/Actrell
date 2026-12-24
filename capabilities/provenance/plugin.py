"""Version actions and commit-time dependency verification."""

from . import view
from ...kernel.capabilities import Capability, OperationSpec
from ...kernel.schema import ActionSpec, Field, Access
from ...kernel.errors import InvalidState, PermissionDenied
from ..assembly.batch import normalize_rows
from ..assembly.fields import BRIEF, STRINGS, FILE
from ..delegation.operations import grant_inputs


def check_publish(work, action):
    if work.assignment and not work.assignment["output_dir"]:
        raise PermissionDenied("read-only assignment")


def get_artifacts(work, call):
    args = call.params
    return work.artifacts.view(args["ref"], brief=args["brief"])


def normalize(work, action, rows):
    from . import registration

    return normalize_rows(work, action, rows, registration.normalize)


def register(work, args):
    from . import registration

    return registration.register(work, args)


def replay(work, call, result):
    from . import registration

    return registration.replay(work, call.action, result, call.request_id)


def preview(work, event, details):
    if work.assignment and event == "publish":
        details["sources"] = [ref for ref in details["sources"] if work.artifacts.visible(work.artifacts.items[ref])]
    return details


def check_inputs(work, action):
    if work.assignment:
        for ref in work.artifacts.active_inputs(work.assignment):
            if work.artifacts.stale([ref]):
                raise InvalidState(f"assignment input is stale: {ref}", action=action, ref=ref)


PROVENANCE = Capability(
    "provenance",
    project=view.project, preview=preview,
    queries={
        "current": lambda work, refs: not work.artifacts.stale(refs), "accepted": view.accepted,
        "version_issue": lambda work, ref: work.artifacts.issue([ref]),
    },
    actions={
        "artifacts": ActionSpec("read", get_artifacts, {"brief": BRIEF, "ref": STRINGS},
                                description="inspect accessible versions", access=Access(use="provenance", public=True)),
        "publish": ActionSpec("write", register, {**FILE, "sources": Field(repeat=True, item_name="source")},
                              description="register output versions and sources", batch=True, normalize_rows=normalize, replay=replay,
                              access=Access(use="provenance", feature="local-files", guard=check_publish)),
        "add-input": ActionSpec("write", register, FILE, batch=True, description="register original files",
                              normalize_rows=normalize, replay=replay,
                              access=Access(use="provenance", feature="local-files", primary=True)),
    },
    initial=lambda start: {"workspace": str(start.workspace), "artifacts": {}, "latest": {}, "expected": start.expected},
    verify=lambda work: work.artifacts.files.verify(),
    guard=check_inputs,
    operations={"grant-inputs": OperationSpec(grant_inputs, Access(use="provenance", feature="delegation"))},
    grants={"use-child-outputs": Access(use="provenance")},
)
