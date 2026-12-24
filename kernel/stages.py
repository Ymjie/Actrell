"""Create instances and switch the active stage in a single draft."""

from copy import deepcopy
from uuid import uuid4

from .access import apply_operations
from .contracts import Definition, Request
from .policy import decide, observe
from .schema import Access, ActionSpec, Field
from .state import Draft, Snapshot, Stage, WORK_SCHEMA
from .store import Store


def new_stage(model: Definition, number: int) -> Stage:
    return Stage(
        id=f"s{number}", model=model.name, version=model.version, instance_id="inst-" + uuid4().hex,
        settings=deepcopy(model.settings), uses=list(model.uses), required_uses=[], status="active",
        features=[], stage_requirements=[], work_requirements=[], snapshot=None,
    )


def initialize(work: Draft, previous: str | None, params: dict):
    request = Request("activate", {**params, "previous": previous})
    decision = decide(work, request)
    apply_operations(work, decision.operations, request.action)
    work.changed("activated", previous=previous, result=decision.result)


def create(store: Store, model: Definition, *, stage: Stage | None = None, context=None,
           params=None, prepare=None, project=None) -> dict:
    stage = stage or new_stage(model, 1)
    data = Snapshot(
        schema_version=WORK_SCHEMA, id=store.work_id, revision=0, status="active",
        project=store.location.project, host=store.location.host, current_stage=stage["id"],
        stages={stage["id"]: stage}, requests={}, member_requests={}, extensions=store.registry.initial(context),
    )
    work = store.from_snapshot(data, model)
    initialize(work, None, params or {})
    observe(work)
    response = work.response(**project(work)) if project else work.response()
    store.initialize(work, prepare)
    return response


def switch(work: Draft, model: Definition, stage: Stage, *, params=None, details=None):
    origin = work.stage
    origin.update(status="sealed", sealed_revision=work.base_revision + 1)
    work.changed("sealed", next_stage=stage["id"], **(details or {}))
    work.data["stages"][stage["id"]] = stage
    work.data["current_stage"] = stage["id"]
    work.attach(stage, model)
    initialize(work, origin["id"], params or {})


def transition(work: Draft, args):
    target = work.store.load_model(args.params["model"])
    stage = new_stage(target, len(work.data["stages"]) + 1)
    switch(work, target, stage)
    return work.response(to_stage=stage["id"], reused=False)


TRANSITION = ActionSpec(
    "write", transition, {"model": Field(required=True)}, required_options=("expected_revision", "request_id"),
    access=Access(primary=True), operations_first=True,
)
