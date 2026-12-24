"""Load the collaboration architecture selected for a project."""

from __future__ import annotations

from copy import deepcopy
from functools import cached_property
from typing import Any

from ..capabilities import Runtime, declared_uses
from ..capabilities.architectures import Driver
from ..kernel import DeclarationError, identifier, names, read_json, resource
from .project import Project, architecture_version


def validate_actions(actions):
    if not isinstance(actions, dict):
        raise DeclarationError("expected an action map")
    for action, declaration in actions.items():
        identifier(action)
        if not isinstance(declaration, dict) or declaration.keys() - {"mode", "params"}:
            raise DeclarationError(f"invalid declaration for {action}")
        if declaration.get("mode") not in ("read", "write"):
            raise DeclarationError(f"{action}: expected read or write")
        params = declaration.get("params", {})
        if not isinstance(params, dict):
            raise DeclarationError(f"{action}: expected a parameter map")
        for key, param in params.items():
            identifier(key)
            if not isinstance(param, dict) or param.keys() - {"type", "required", "repeat"}:
                raise DeclarationError(f"invalid parameter {key}")
            if param.get("type", "str") not in ("str", "int", "json", "flag"):
                raise DeclarationError(f"invalid type for {key}")
            if any(type(param.get(field, False)) is not bool for field in ("required", "repeat")):
                raise DeclarationError(f"invalid parameter options for {key}")
            if param.get("type") == "flag" and param.get("repeat"):
                raise DeclarationError(f"cannot repeat flag {key}")
    return actions


class Architecture:
    def __init__(self, name: str, *, settings: dict[str, Any] | None = None, project: Project):
        self.name = identifier(name)
        self.project = project
        self.root = project.architectures().get(self.name)
        if self.root is None:
            raise DeclarationError(f"unknown architecture: {name}")
        config = read_json(resource(self.root, "architecture.json"))
        if config.get("schema_version") != 1 or type(config.get("schema_version")) is not int:
            raise DeclarationError(f"{name}: unsupported architecture schema")
        self.version = architecture_version(config, name)
        unknown = config.keys() - {
            "schema_version",
            "title",
            "protocol",
            "handoff",
            "roles",
            "driver",
            "version",
            "architecture_api",
            "summary",
            "cost",
            "limits",
            "requires",
            "features",
            "required_features",
            "feature_requires",
            "identities",
            "permissions",
            "main",
            "default_criterion",
            "actions",
            "uses",
        }
        if unknown:
            raise DeclarationError(f"{name}: unknown architecture fields: {sorted(unknown)}")
        self.title = config.get("title")
        self.uses = declared_uses(config, name)
        roles = config.get("roles", {})
        self.requires = names(config.get("requires", []), "requires")
        self.features = names(config.get("features", []), "features")
        self.required_features = names(config.get("required_features", []), "required_features")
        if set(self.required_features) - set(self.features):
            raise DeclarationError(f"{name}: undeclared required feature")
        self.feature_requires = config.get("feature_requires", {})
        if not isinstance(self.feature_requires, dict) or self.feature_requires.keys() - set(self.features):
            raise DeclarationError(f"{name}: invalid feature requirements")
        for dependencies in self.feature_requires.values():
            names(dependencies, "feature_requires")
        self.identities = config.get("identities", {})
        self.default_criterion = config.get("default_criterion")
        if self.default_criterion not in (None, "outcome"):
            raise DeclarationError(f"{name}: default_criterion must be outcome")
        self.actions = validate_actions(config.get("actions", {}))
        self.permissions = config.get("permissions", {})
        if not isinstance(self.title, str) or not self.title.strip() or not isinstance(roles, dict):
            raise DeclarationError(f"{name}: expected title and optional role map")
        if not isinstance(self.identities, dict) or (
            "permissions" in config and not isinstance(self.permissions, dict)
        ):
            raise DeclarationError(f"{name}: expected identity and permission maps")
        for role, identity in self.identities.items():
            identifier(role)
            identifier(identity)
        allowed = Runtime.permissions() | {f"coord:{key}" for key in self.actions}
        for identity, actions in self.permissions.items():
            identifier(identity)
            unknown = set(names(actions, "permissions")) - allowed
            if unknown:
                raise DeclarationError(f"{name}: unknown permissions: {sorted(unknown)}")
        self.guides = {
            key: str(resource(self.root, config[key])) for key in ("protocol", "handoff") if key in config
        }
        self._main = resource(self.root, config["main"]) if "main" in config else None
        self._role_files = {identifier(role): resource(self.root, path) for role, path in roles.items()}
        self.roles = tuple(self._role_files)
        if settings is not None and not isinstance(settings, dict):
            raise DeclarationError(f"{name}: expected an object for architecture settings")
        self.settings = deepcopy(project.settings.get(name, {}) if settings is None else settings)
        self.driver_path = resource(self.root, config["driver"]) if "driver" in config else None
        if self.actions and not self.driver_path:
            raise DeclarationError(f"{name}: declared actions require a driver")

    @cached_property
    def driver(self):
        if self.driver_path is None:
            return None
        from .drivers import load_driver

        implementation = load_driver(self.driver_path, self.root.parent)
        if self.actions and implementation.decide is Driver.decide:
            raise DeclarationError(f"{self.name}: declared actions require decide")
        return implementation

    def identity(self, role: str) -> str:
        if role not in self._role_files:
            raise DeclarationError(f"{self.name}: unknown role: {role}")
        return self.identities.get(role, role)

    def instructions(self, role: str | None) -> str:
        if role is None:
            return self._main.read_text(encoding="utf-8") if self._main else ""
        if role not in self._role_files:
            raise DeclarationError(f"{self.name}: unknown role: {role}")
        return self._role_files[role].read_text(encoding="utf-8")

    def require(self, host, features, source="selected") -> None:
        missing = set(features) - set(self.features)
        if missing:
            candidates = [
                name
                for name, spec in self.project.summaries().items()
                if set(features) <= set(spec.get("features", []))
            ]
            raise DeclarationError(
                f"{source} architecture {self.name} lacks required features: {sorted(missing)}. "
                f"Architectures supporting this request: {candidates}"
            )
        needed = set(self.requires)
        for feature in features:
            needed.update(self.feature_requires.get(feature, []))
        host.require(*needed)
