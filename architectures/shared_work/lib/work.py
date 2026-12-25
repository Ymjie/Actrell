"""Create the work document and reserve its workspace atomically."""

from contextlib import contextmanager, suppress
from pathlib import Path
from secrets import token_hex

from ....kernel import Field, InvalidState, names
from ....kernel.values import distinct
from .artifacts import Artifacts, artifact_name, overlaps
from ....kernel.storage import write_json
from .coordination import check_member


inputs = {
    "workspace": Field(), "delivery_dir": Field(description="destination for accepted files"),
    "expect": Field(repeat=True, description="expected output name"), "constraint": Field(repeat=True),
    "criterion": Field(repeat=True, description="condition to verify at acceptance"),
}


def initial_state(store, settings, args):
    maximum = settings.get("max_members")
    if maximum is not None and (type(maximum) is not int or maximum < 1):
        raise ValueError("max_members must be a positive integer")
    if type(settings.get("member_delegation", False)) is not bool:
        raise ValueError("member_delegation must be a boolean")
    project = store.project
    work_id = store.work_id
    workspace = project.directory(args["workspace"] or f"work/{work_id}")
    if overlaps(workspace, project.state) or (workspace.exists() and not workspace.is_dir()):
        raise ValueError("choose a workspace outside project state")
    destination = None
    if args["delivery_dir"]:
        folder = project.directory(args["delivery_dir"])
        if overlaps(folder, project.state) or workspace.is_relative_to(folder):
            raise ValueError("invalid delivery directory")
        destination = str(folder)
    expected = [artifact_name(key) for key in args["expect"]]
    if len({name.casefold() for name in expected}) != len(expected):
        raise ValueError("duplicate expected name")
    return dict(
        baselines={}, grants=[], reviews={}, criterion_reviews={},
        board={"items": {}, "events": []}, facts=[],
        native=None, constraints=names(args["constraint"], "constraints"), decisions=[],
        assignments={}, replies={}, workspace=str(workspace), expected=expected, artifacts={}, latest={},
        criteria=distinct(names(args["criterion"], "criteria")), evidence=[],
        delivery_dir=destination, deliveries={},
    )


def validate(state):
    for key in ("artifacts", "latest", "assignments", "replies", "deliveries",
                "baselines", "reviews", "criterion_reviews", "board"):
        if not isinstance(state.get(key), dict):
            raise InvalidState(f"invalid work collection: {key}")
    for key in ("criteria", "evidence", "constraints", "decisions", "expected", "grants", "facts"):
        if not isinstance(state.get(key), list):
            raise InvalidState(f"invalid work collection: {key}")
    if not {"workspace", "delivery_dir", "native"} <= state.keys():
        raise InvalidState("invalid work item fields")


def attach(work, request):
    work.assignment = None
    if not work.actor.primary:
        work.assignment = work.state["assignments"][work.actor.id]
        reply_for = None
        if work.store.source == "host" and request and request.action == "receive":
            reply_for = request.params["assignment"]
        check_member(work.state, work.assignment, reply_for)
    work.artifacts = Artifacts(work)
    work.criteria = work.state["criteria"] or [work.data["outcome"]]


def verify(work):
    work.artifacts.files.verify()


@contextmanager
def prepare_workspace(work):
    workspace = Path(work.state["workspace"])
    created = False
    try:
        try:
            workspace.mkdir(parents=True, mode=0o700)
            created = True
        except FileExistsError:
            if not workspace.is_dir() or workspace.resolve() != workspace:
                raise
        write_json(work.store.directory / "entry.json", {"seed": token_hex(32)})
        yield
    except BaseException:
        if created and not work.store.path.exists():
            with suppress(OSError):
                workspace.rmdir()
        raise
