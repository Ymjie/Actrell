"""Built-in collaboration architectures and host-aware selection."""

from copy import deepcopy

from ..kernel import DeclarationError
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


class Architecture:
    """Bind static definitions to the existing stage executor during the migration."""

    default_criterion = "outcome"

    def __init__(self, name, *, project, settings=None):
        self.module = model = lookup(name)
        self.name = name
        self.version = model.version
        self.roles = model.roles
        self.permissions = model.permissions
        self.required_features = model.required_features
        self.actions = model.actions
        self.driver = model.driver
        self.uses = ["provenance", "evidence", "delivery"]
        if self.roles:
            self.uses.append("replies")
        self.settings = deepcopy(project.settings.get(name, {}) if settings is None else settings)

    def identity(self, role):
        if role not in self.roles:
            raise DeclarationError(f"{self.name}: unknown role: {role}")
        return self.module.identities.get(role, role)

    def instructions(self, role):
        path = self.roles[role] if role else "roles/main.md"
        return (self.module.root / path).read_text(encoding="utf-8")

    def require(self, host, features, source=None):
        require(self.module, host, features)
