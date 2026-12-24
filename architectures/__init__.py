"""Built-in collaboration architectures and host-aware selection."""

from copy import deepcopy
from uuid import uuid4

from ..kernel import DeclarationError
from ..kernel.values import distinct, nonempty
from . import delegated_work, shared_work, solo

ARCHITECTURES = {
    "solo": solo,
    "delegated-work": delegated_work,
    "shared-work": shared_work,
}


def lookup(name):
    if name not in ARCHITECTURES:
        raise DeclarationError(f"unknown architecture: {name}")
    return ARCHITECTURES[name]


def missing_features(model, host, required=()):
    return model.host_requirements(set(required).union(model.required_features)) - host.allowed


def require(model, host, features):
    missing = set(features) - set(model.features)
    if missing:
        candidates = [key for key, item in ARCHITECTURES.items() if set(features) <= set(item.features)]
        raise DeclarationError(f"{model.name} lacks required features: {sorted(missing)}. "
                               f"Architectures supporting this request: {candidates}")
    host.require(*model.host_requirements(set(features)))


def select(host, architecture, by, required):
    if architecture:
        return lookup(architecture).name, by or "model"
    if by:
        raise DeclarationError("by requires architecture")
    available = [key for key, model in ARCHITECTURES.items()
                 if set(required) <= set(model.features) and not missing_features(model, host, required)]
    if host.project.default in available:
        return host.project.default, "project"
    if len(available) == 1:
        return available[0], "installed"
    if not available:
        raise DeclarationError("no available architecture for this host and requirements")
    raise DeclarationError(f"choose architecture from {sorted(available)} or set default_architecture")


def new_stage(host, architecture, by, name, reason, number, requirements, local, inherited):
    model = lookup(architecture)
    features = distinct([*model.required_features, *requirements, *local])
    require(model, host, features)
    stage = {
        "id": f"s{number}", "instance_id": "inst-" + uuid4().hex, "status": "active", "snapshot": None,
        "model": model.name, "version": model.version, "name": nonempty(name), "reason": nonempty(reason),
        "settings": deepcopy(host.project.settings.get(model.name, {})), "chosen_by": by,
        "inherited": inherited, "stage_requirements": distinct(local), "work_requirements": requirements,
        "features": features,
    }
    return stage, model.initial_state(stage["settings"])
