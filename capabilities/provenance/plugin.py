"""Version actions and commit-time dependency verification."""

from ...kernel.capabilities import Capability
from ...kernel.schema import ActionSpec, Field, Access
from ..batch import normalize_rows
from ...kernel.errors import PermissionDenied
from ..fields import BRIEF, STRINGS, FILE


def check_publish(work, action):
    if work.assignment and not work.assignment["output_dir"]:
        raise PermissionDenied("read-only assignment")


def get_artifacts(work, args):
    return work.artifacts.view(args["ref"], brief=args["brief"])


def normalize(work, action, rows):
    from . import registration

    return normalize_rows(work, action, rows, registration.normalize)


def register(work, args):
    from . import registration

    return registration.register(work, args)


def replay(work, action, result, key):
    from . import registration

    return registration.replay(work, action, result, key)


PROVENANCE = Capability(
    "provenance",
    actions={
        "artifacts": ActionSpec("read", get_artifacts, {"brief": BRIEF, "ref": STRINGS}, access=Access(use="provenance")),
        "publish": ActionSpec("write", register, {**FILE, "sources": STRINGS}, batch=True,
                              normalize_rows=normalize, replay=replay,
                              access=Access(use="provenance", feature="local-files", guard=check_publish)),
        "add-input": ActionSpec("write", register, FILE, batch=True,
                              normalize_rows=normalize, replay=replay,
                              access=Access(use="provenance", feature="local-files", primary=True)),
    },
    initial=lambda start: {"workspace": str(start.workspace), "artifacts": {}, "latest": {}, "expected": start.expected},
    verify=lambda work: work.artifacts.files.verify(),
    grants={"grant-inputs": Access(use="provenance", feature="delegation"),
            "use-child-outputs": Access(use="provenance")},
)
