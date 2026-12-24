"""Stage boundaries, preflight, progress and host reconciliation."""

from __future__ import annotations

import shutil
from contextlib import suppress
from secrets import token_hex
from uuid import uuid4
from dataclasses import dataclass
from pathlib import Path

from .requests import REGISTRY

from .provenance.artifacts import artifact_name, overlaps
from ..kernel.declarations import names
from ..kernel.storage import write_json
from .delegation.context import context
from .manifest import required_uses
from ..kernel.policy import observe
from .lifecycle import initialize, new_stage
from ..kernel.values import distinct, nonempty
from .state import WORK_SCHEMA, Store, WorkItem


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
    data = {
        "schema_version": WORK_SCHEMA,
        "id": work_id,
        "revision": 0,
        "status": "active",
        "project": str(project.root),
        "host": host.name,
        "extensions": REGISTRY.initial(Startup(
            host, workspace, destination, expected, outcome, names(args["constraint"], "constraints"),
            distinct(names(args["criterion"], "criteria")),
        )),
        "current_stage": "s1",
        "stages": {"s1": stage},
        "requests": {},
        "member_requests": {},
    }
    store = Store(host, work_id, load_model, capacity=capacity)
    work_item = WorkItem(store, data, model)
    initialize(work_item)
    observe(work_item)
    response = work_item.response(**context(work_item))
    store.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    workspace_created = False
    try:
        try:
            workspace.mkdir(parents=True, mode=0o700)
            workspace_created = True
        except FileExistsError:
            if not workspace.is_dir() or workspace.resolve() != workspace:
                raise
        (store.directory / "work.lock").touch(mode=0o600)
        write_json(store.directory / "entry.json", {"seed": token_hex(32)})
        store.write(work_item)
    except BaseException:
        if not store.path.exists():
            shutil.rmtree(store.directory, ignore_errors=True)
            if workspace_created:
                with suppress(OSError):
                    workspace.rmdir()
        raise
    return response
