"""Built-in collaboration architectures and host-aware selection."""

from copy import deepcopy
from importlib import import_module

from ..kernel import DeclarationError
from ..kernel.values import distinct

ARCHITECTURES = {
    "solo": "solo",
    "delegated-work": "delegated_work",
    "shared-work": "shared_work",
    "vote": "vote",
}


def lookup(name):
    if name not in ARCHITECTURES:
        raise DeclarationError(f"unknown architecture: {name}")
    return import_module("." + ARCHITECTURES[name], __package__)


def missing_features(model, host, required=()):
    return model.host_requirements(set(required).union(model.required_features)) - host.allowed


def require(model, host, features):
    missing = set(features) - set(model.features)
    if missing:
        candidates = [key for key in ARCHITECTURES if set(features) <= set(lookup(key).features)]
        raise DeclarationError(f"{model.name} lacks required features: {sorted(missing)}. "
                               f"Architectures supporting this request: {candidates}")
    host.require(*model.host_requirements(set(features)))


def select(host, architecture, by, required):
    if architecture:
        return lookup(architecture).name, by or "model"
    if by:
        raise DeclarationError("by requires architecture")

    def supports(model):
        return set(required) <= set(model.features) and not missing_features(model, host, required)

    default = host.project.default
    if default in ARCHITECTURES and supports(lookup(default)):
        return default, "project"
    models = (lookup(key) for key in ARCHITECTURES if key != default)
    available = [model.name for model in models if getattr(model, "automatic", True) and supports(model)]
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
