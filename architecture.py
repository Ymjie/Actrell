"""Load one installed collaboration model, separate from the application being served."""
from __future__ import annotations

import importlib.util
import sys
from functools import cached_property
from pathlib import Path
from typing import Any, Callable

from .catalog import APP_SCHEMA, CatalogError, read_json, resource
from .project import Project, identifier, names, version


class Driver:
    """Optional behavior supplied by an installed architecture, never by a task."""

    def __init__(self, settings: dict[str, Any]):
        self.settings = settings
        self.directory: Path | None = None
        self.actor_id = "main"

    def authorize(self, action: str, actor: dict, goal: dict, details: dict) -> None:
        """Raise ValueError to deny an action. Called under the goal lock."""

    def observe(self, event: str, goal: dict, details: dict) -> None:
        """React to an activation, assignment, result, or lifecycle transition."""

    def gaps(self, goal: dict, accepted: set[str], deliver: list[str]) -> list[str]:
        """Architecture-specific conditions for accepting the goal."""
        return []

    def workspace(self, actor: dict, goal: dict, arguments: list[str]) -> dict:
        raise CatalogError("this architecture has no shared workspace")

    def commands(self) -> dict[str, Callable[[list[str]], int]]:
        return {}

    def services(self) -> dict[str, Any]:
        """Optional in-process interfaces for application code."""
        return {}

    def prepare(self, request: dict[str, Any]) -> dict[str, Any]:
        return {}

    def validate(self, request: dict[str, Any], reply: dict[str, Any]) -> None:
        """Raise ValueError when an architecture-specific constraint fails."""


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
    def __init__(self, name: str, *, settings: dict[str, Any] | None = None, project: Project | None = None):
        self.name = identifier(name)
        project = project or Project()
        self.root = project.architectures().get(name)
        if self.root is None:
            raise CatalogError(f"unknown architecture: {name}")
        config = read_json(resource(self.root, "architecture.json"))
        if config.get("schema_version") != 1 or type(config.get("schema_version")) is not int:
            raise CatalogError(f"{name}: unsupported architecture schema")
        unknown = config.keys() - {
            "schema_version", "title", "protocol", "handoff", "roles", "driver", "version", "trellis_api",
            "summary", "cost", "limits", "requires", "features", "required_features", "feature_requires",
            "identities", "permissions", "main",
        }
        if unknown:
            raise CatalogError(f"{name}: unknown architecture fields: {sorted(unknown)}")
        self.version = version(config, name)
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
        self.permissions = config.get("permissions")
        if not isinstance(self.title, str) or not self.title.strip() or not isinstance(self.roles, dict):
            raise CatalogError(f"{name}: expected title and optional role map")
        if not isinstance(self.identities, dict) or ("permissions" in config and not isinstance(self.permissions, dict)):
            raise CatalogError(f"{name}: expected identity and permission maps")
        for role, identity in self.identities.items():
            identifier(role)
            identifier(identity)
        for identity, actions in (self.permissions or {}).items():
            identifier(identity)
            names(actions, "permissions")
        self.guides = {
            key: str(resource(self.root, config[key]))
            for key in ("protocol", "handoff") if key in config
        }
        self.main = resource(self.root, config["main"]) if "main" in config else None
        if settings is not None and not isinstance(settings, dict):
            raise CatalogError(f"{name}: expected an object for architecture settings")
        driver = load_driver(resource(self.root, config["driver"])) if "driver" in config else Driver
        self.driver = driver(project.settings.get(name, {}) if settings is None else settings)

    def identity(self, role: str) -> str:
        return self.identities.get(role, identifier(role))

    def require(self, host, features, source="selected", *, persistent=True) -> None:
        missing = set(features) - set(self.features)
        if missing:
            raise CatalogError(f"{source} architecture {self.name} lacks required features: {sorted(missing)}")
        needed = set(self.requires)
        for feature in features:
            needed.update(self.feature_requires.get(feature, []))
        host.require(*needed)
        if "delegation" in needed and not persistent:
            raise CatalogError("use --persist for features needing host sessions")

    def authorize(self, action: str, actor: dict, goal: dict, **details) -> None:
        identity = actor["identity"]
        if self.permissions is not None and action not in self.permissions.get(identity, []):
            raise CatalogError(f"{self.name}: {identity} cannot {action}")
        self.driver.authorize(action, actor, goal, details)

    def role_file(self, name: str) -> Path:
        if identifier(name) not in self.roles:
            raise CatalogError(f"{self.name}: unknown role: {name}")
        return resource(self.root, self.roles[name])

    def service(self, name: str) -> Any:
        try:
            return self.driver.services()[identifier(name)]
        except KeyError as exc:
            raise CatalogError(f"{self.name}: unavailable architecture service: {name}") from exc

    def check(self) -> None:
        for name in self.roles:
            self.role_file(name)


class Application:
    """Business metadata. A bound goal supplies the same architecture instance to all apps."""

    def __init__(self, root: Path, *, architecture: Architecture | str | None = None, project: Project | None = None):
        self.root = root.expanduser().resolve()
        self.project = project or Project()
        config = read_json(resource(self.root, "application.json"))
        self.descriptor = config
        self.schema = config.get("schema_version")
        if type(self.schema) is not int or self.schema not in (1, APP_SCHEMA):
            raise CatalogError(f"{root}: unsupported application schema")
        unknown = config.keys() - {
            "schema_version", "id", "architecture", "modules", "settings", "summary", "version", "trellis_api",
            "recommendations", "policies", "contracts", "module_root",
        }
        if unknown:
            raise CatalogError(f"{root}: unknown application fields: {sorted(unknown)}")
        self.name = identifier(config.get("id"))
        self.version = version(config, self.name)
        self.summary = config.get("summary", self.name)
        self.recommendations = names(config.get("recommendations", []), "recommendations")
        self.policies = names(config.get("policies", []), "policies")
        self.contract_file = config.get("contracts")
        self.module_ids = None
        if self.schema == APP_SCHEMA:
            modules = names(config.get("modules"), "application.json modules")
            if not modules or len(modules) != len(set(modules)):
                raise CatalogError("application.json: declare a nonempty list of unique module IDs")
            self.module_ids = tuple(identifier(name) for name in modules)
            self.modules = self.root / identifier(config.get("module_root", "modules"))
        else:
            if "module_root" in config:
                raise CatalogError("module_root requires application schema 2")
            self.modules = self.root / identifier(config.get("modules", "skills"))
        if not self.modules.is_dir() or not self.modules.resolve().is_relative_to(self.root):
            raise CatalogError(f"missing or external modules directory: {self.modules}")
        self._bound = architecture
        self.legacy = config.get("architecture")
        self._settings = config.get("settings", self.project.legacy_settings.get(self.name, {}))
        if not isinstance(self._settings, dict):
            raise CatalogError("application settings must be grouped by architecture")

    @cached_property
    def contracts(self) -> dict:
        if self.contract_file is None:
            return {}
        doc = read_json(resource(self.root, self.contract_file))
        if (type(doc.get("schema_version")) is not int or doc["schema_version"] != 1
                or not isinstance(doc.get("formats"), dict)):
            raise CatalogError(f"{self.name}: expected a versioned format contract map")
        return doc["formats"]

    @cached_property
    def architecture(self) -> Architecture:
        if isinstance(self._bound, Architecture):
            return self._bound
        name, _ = self.project.select(user=self._bound, legacy=self.legacy)
        return Architecture(name, settings=self._settings.get(name), project=self.project)
