"""Load the collaboration architecture selected for a project."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..core.architectures import Driver
from ..core.declarations import CatalogError, identifier, names, read_json, resource
from .drivers import load_driver
from .project import Project, architecture_version


class Architecture:
    def __init__(self, name: str, *, settings: dict[str, Any] | None = None, project: Project):
        self.name = identifier(name)
        self.project = project
        self.root = project.architectures().get(self.name)
        if self.root is None:
            raise CatalogError(f"unknown architecture: {name}")
        config = read_json(resource(self.root, "architecture.json"))
        if config.get("schema_version") != 1 or type(config.get("schema_version")) is not int:
            raise CatalogError(f"{name}: unsupported architecture schema")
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
        }
        if unknown:
            raise CatalogError(f"{name}: unknown architecture fields: {sorted(unknown)}")
        self.title = config.get("title")
        roles = config.get("roles", {})
        self.requires = names(config.get("requires", []), "requires")
        self.features = names(config.get("features", []), "features")
        self.required_features = names(config.get("required_features", []), "required_features")
        if set(self.required_features) - set(self.features):
            raise CatalogError(f"{name}: undeclared required feature")
        self.feature_requires = config.get("feature_requires", {})
        if not isinstance(self.feature_requires, dict) or self.feature_requires.keys() - set(self.features):
            raise CatalogError(f"{name}: invalid feature requirements")
        for dependencies in self.feature_requires.values():
            names(dependencies, "feature_requires")
        self.identities = config.get("identities", {})
        self.permissions = config.get("permissions", {})
        if not isinstance(self.title, str) or not self.title.strip() or not isinstance(roles, dict):
            raise CatalogError(f"{name}: expected title and optional role map")
        if not isinstance(self.identities, dict) or (
            "permissions" in config and not isinstance(self.permissions, dict)
        ):
            raise CatalogError(f"{name}: expected identity and permission maps")
        for role, identity in self.identities.items():
            identifier(role)
            identifier(identity)
        for identity, actions in self.permissions.items():
            identifier(identity)
            names(actions, "permissions")
        self.guides = {
            key: str(resource(self.root, config[key])) for key in ("protocol", "handoff") if key in config
        }
        self._main = resource(self.root, config["main"]) if "main" in config else None
        self._role_files = {identifier(role): resource(self.root, path) for role, path in roles.items()}
        self.roles = tuple(self._role_files)
        if settings is not None and not isinstance(settings, dict):
            raise CatalogError(f"{name}: expected an object for architecture settings")
        driver = load_driver(resource(self.root, config["driver"]), self.root.parent) if "driver" in config else Driver
        self.driver = driver(deepcopy(project.settings.get(name, {}) if settings is None else settings))

    def identity(self, role: str) -> str:
        if role not in self._role_files:
            raise CatalogError(f"{self.name}: unknown role: {role}")
        return self.identities.get(role, role)

    def instructions(self, role: str | None) -> str:
        if role is None:
            return self._main.read_text(encoding="utf-8") if self._main else ""
        if role not in self._role_files:
            raise CatalogError(f"{self.name}: unknown role: {role}")
        return self._role_files[role].read_text(encoding="utf-8")

    def require(self, host, features, source="selected") -> None:
        missing = set(features) - set(self.features)
        if missing:
            candidates = [
                name
                for name, spec in self.project.summaries().items()
                if set(features) <= set(spec.get("features", []))
            ]
            raise CatalogError(
                f"{source} architecture {self.name} lacks required features: {sorted(missing)}. "
                f"Architectures supporting this request: {candidates}"
            )
        needed = set(self.requires)
        for feature in features:
            needed.update(self.feature_requires.get(feature, []))
        host.require(*needed)
