"""Create the work document and reserve its workspace atomically."""

from contextlib import contextmanager, suppress
from pathlib import Path
from secrets import token_hex

from ..kernel import WORK_SCHEMA, names
from ..kernel.storage import write_json
from ..kernel.values import distinct, nonempty
from .artifacts import artifact_name, overlaps


def create(store, stage, state, args):
    host = store.host
    project = host.project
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
    outcome = nonempty(args["outcome"])
    data = {
        "schema_version": WORK_SCHEMA, "id": work_id, "project": str(project.root), "host": host.name,
        "revision": 0, "status": "active", "current_stage": stage["id"], "stages": {stage["id"]: stage},
        "requests": {}, "member_requests": {}, "native": None,
        "outcome": outcome, "constraints": names(args["constraint"], "constraints"), "decisions": [],
        "host_features": sorted(host.supported), "recovery_actions": list(host.recovery_actions),
        "main_history": [host.identity()], "assignments": {}, "replies": {},
        "workspace": str(workspace), "expected": expected, "artifacts": {}, "latest": {},
        "criteria": distinct(names(args["criterion"], "criteria")), "evidence": [],
        "delivery_dir": destination, "deliveries": {},
    }
    work = store.from_snapshot(data)
    work.start_stage(state)
    response = work.response(**work.model.context(work))
    store.initialize(work, prepare_workspace)
    return response


@contextmanager
def prepare_workspace(work):
    workspace = Path(work.data["workspace"])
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
