"""Load project-selected collaboration architecture plugins for the CLI."""

from __future__ import annotations

import importlib.util
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..core.declarations import (
    CatalogError,
    identifier,
    names,
    read_json,
    resource,
    version,
)
from ..plugins import Driver
from .project import Project


def load_driver(path: Path) -> type[Driver]:
    # Load the driver as a package so sibling imports stay local to this architecture.
    name = f"_trellis_arch_{path.parent.name.replace('-', '_')}_{abs(hash(path))}"
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=[str(path.parent)])
    if not spec or not spec.loader:
        raise CatalogError(f"cannot load architecture driver: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        implementation = getattr(module, "Implementation", None)
        if not isinstance(implementation, type) or not issubclass(implementation, Driver):
            raise CatalogError(f"{path}: expected Implementation(Driver)")
        return implementation
    except (ImportError, SyntaxError, AttributeError) as exc:
        raise CatalogError(f"invalid architecture driver {path}: {exc}") from exc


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
        unknown = config.keys() - {
            "schema_version",
            "title",
            "protocol",
            "handoff",
            "roles",
            "driver",
            "version",
            "trellis_api",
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
        self.version = version(config, name)
        self.api = config["trellis_api"]
        self.title = config.get("title")
        self.roles = config.get("roles", {})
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
        if not isinstance(self.title, str) or not self.title.strip() or not isinstance(self.roles, dict):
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
        self.main = resource(self.root, config["main"]) if "main" in config else None
        if settings is not None and not isinstance(settings, dict):
            raise CatalogError(f"{name}: expected an object for architecture settings")
        driver = load_driver(resource(self.root, config["driver"])) if "driver" in config else Driver
        self.driver = driver(deepcopy(project.settings.get(name, {}) if settings is None else settings))

    def identity(self, role: str) -> str:
        return self.identities.get(role, identifier(role))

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

    def authorize(self, action: str, actor: dict, goal: dict, **details) -> None:
        identity = actor["identity"]
        if action not in self.permissions.get(identity, []):
            raise CatalogError(f"{self.name}: {identity} cannot {action}")
        self.driver.authorize(action, actor, goal, details)

    def role_file(self, name: str) -> Path:
        if identifier(name) not in self.roles:
            raise CatalogError(f"{self.name}: unknown role: {name}")
        return resource(self.root, self.roles[name])

    def check(self) -> None:
        for name in self.roles:
            self.role_file(name)
