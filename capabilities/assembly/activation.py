"""Stage boundaries, preflight, progress and host reconciliation."""

from __future__ import annotations

from contextlib import contextmanager, suppress
from secrets import token_hex
from uuid import uuid4
from dataclasses import dataclass
from pathlib import Path

from ...kernel.declarations import names
from ...kernel.stages import create
from ...kernel.storage import write_json
from ...kernel.values import distinct, nonempty
from ..delegation.context import context
from ..provenance.artifacts import artifact_name, overlaps
from .lifecycle import new_stage
from .manifest import required_uses
from .state import Store


@dataclass(frozen=True, slots=True)
class Startup:
    host: object
    workspace: Path
    destination: str | None
    expected: list[str]
    outcome: str
    constraints: list[str]
    criteria: list[str]


def activate(host, args, load_model, *, capacity=None):
    project = host.project
    needed = required_uses(args["criterion"], args["expect"], args["delivery_dir"])
    name, by = project.select(args["architecture"], args["by"], host=host,
                              required=[*args["require"], *args["stage_require"]], required_uses=needed)
    model = load_model(name)
    requirements = distinct(names(args["require"], "features"))
    stage = new_stage(model, by, args["name"] or name, args["reason"] or by, 1, requirements, [],
                      args["stage_require"], needed)
    model.require(host, stage["features"], by)
    work_id = "w-" + uuid4().hex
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
    start = Startup(host, workspace, destination, expected, outcome, names(args["constraint"], "constraints"),
                    distinct(names(args["criterion"], "criteria")))
    store = Store(host, work_id, load_model, capacity=capacity)
    return create(store, model, stage=stage, context=start, prepare=prepare_workspace, project=context,
                  params={"outcome": outcome, "inherited": stage["inherited"]})


@contextmanager
def prepare_workspace(work):
    workspace = Path(work.ext("provenance")["workspace"])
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
