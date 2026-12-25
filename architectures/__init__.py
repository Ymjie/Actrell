"""Built-in collaboration architectures and host-aware selection."""

from copy import deepcopy

from ..kernel import DeclarationError
from ..kernel.values import distinct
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


def configure(host, name, by, args):
    model = lookup(name)
    features = distinct([*model.required_features, *args["require"]])
    require(model, host, features)
    return {
        "id": name, "version": model.version, "chosen_by": by, "reason": args["reason"] or by,
        "settings": deepcopy(host.project.settings.get(name, {})), "features": features,
    }
