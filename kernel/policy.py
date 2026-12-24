"""Project the current draft, evaluate policy and reduce observable events."""

from collections.abc import Mapping

from .contracts import Decision, Driver, Kernel, Request
from .declarations import names
from .errors import PermissionDenied
from .output import structured_output
from .values import freeze, plain


def kernel_view(work) -> Kernel:
    stage = work.stage
    projections = {}

    def ext(name):
        if name not in projections:
            plugin = work.registry.plugins[name]
            value = plugin.project(work) if plugin.project else work.ext(name)
            projections[name] = freeze(value)
        return projections[name]

    def query(capability, name, *args):
        handler = work.registry.plugins[capability].queries[name]
        return freeze(handler(work, *args))

    return Kernel(
        work_id=work.data["id"], status=work.data["status"], next_revision=work.base_revision + 1,
        actor_id=work.actor.id, identity=work.actor.identity, permissions=frozenset(work.permissions),
        stage_id=stage["id"], instance_id=stage["instance_id"], uses=work.uses, features=frozenset(stage["features"]),
        stage_requirements=frozenset(stage["stage_requirements"]),
        work_requirements=frozenset(stage["work_requirements"]), settings=freeze(stage["settings"]),
        state=freeze(work.states[stage["id"]]), ext=ext, query=query,
    )


def invoke(work, method, *args):
    driver = work.model.driver
    if driver is None or getattr(driver, method) is getattr(Driver, method, None):
        return None
    if work.view is None:
        work.view = kernel_view(work)
    try:
        with structured_output():
            result = getattr(driver(), method)(work.view, *args)
    except (TypeError, KeyError, AttributeError, IndexError) as exc:
        raise ValueError(f"{work.model.name}.{method}: {exc}") from exc
    if method == "decide":
        if not isinstance(result, Decision):
            raise ValueError("decide must return a Decision")
        return result
    if not isinstance(result, Mapping):
        raise ValueError(f"{method} must return an object")
    return plain(result)


def guidance_for(work):
    guidance = invoke(work, "guidance") or {}
    actions = names(guidance.pop("actions", list(work.permissions)), "guidance actions")
    return actions, guidance


def decide(work, request):
    if work.model.driver is None:
        return Decision()
    result = invoke(work, "decide", Request(request.action, freeze(request.params))) or Decision()
    if result.denial is not None:
        raise PermissionDenied(result.denial)
    if not isinstance(result.operations, (tuple, list)):
        raise ValueError("expected an operation sequence")
    return Decision(plain(result.result), tuple(result.operations))


def observe(work):
    """Reduce each affected instance once before entering the commit lock."""
    current = work.stage
    for key, changes in work.changes.items():
        changes = tuple(change for change in changes if change.observe)
        if not changes:
            continue
        if work.stage["id"] != key:
            work.attach(work.data["stages"][key])
        state = invoke(work, "observe", changes)
        if state is not None:
            work.snapshots[key] = state
            work.states[key] = state
            work.view = None
    if work.stage is not current:
        work.attach(current)
