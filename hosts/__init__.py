"""Translate a portable assignment into a host call, then bind the host's real result."""

from __future__ import annotations

import os
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

from ..core.declarations import API_VERSION, CatalogError, identifier, names, read_json, resource

if TYPE_CHECKING:
    from ..cli.project import Project


def installed() -> list[str]:
    return sorted(path.parent.name for path in Path(__file__).parent.glob("*/adapter.py") if path.is_file())


def entry_script(name: str) -> Path | None:
    directory = Path(__file__).parent / identifier(name)
    declaration = directory / "entry.json"
    if declaration.exists():
        return resource(directory, read_json(declaration).get("script"))
    return None


class HostEnvironment:
    """Capability and identity facts passed to goal transactions."""

    def __init__(self, *, project, name, features, recovery_actions, available, observation):
        self.project = project
        self.name = name
        self.supported = features
        self.allowed = features.copy()
        self.recovery_actions = recovery_actions
        self.observation = observation
        self.reported = available is not None
        configured = self.project.hosts.get(name, {}).get("available")
        for restriction in (configured, available):
            if restriction is not None:
                self.allowed.intersection_update(names(restriction, "available"))

    @property
    def available(self) -> set[str]:
        if self.reported:
            return self.allowed.copy()
        return self.allowed & {"offline", "local-files"}

    def describe(self) -> dict:
        """Adapter methods can prepare requests. Only the host observes native tool execution."""
        return {
            "host": self.name,
            "supported": sorted(self.supported),
            "available": sorted(self.available),
            "unconfirmed": sorted(self.allowed - self.available),
            "native_tools": {
                "execution": "host_mediated",
                "identity": "host_verified" if self.identity().get("verified") else "caller_reported",
                "availability": "caller_reported" if self.reported else "unknown",
            },
        }

    def require(self, *features: str, proposal: bool = False) -> None:
        missing = set(features) - self.allowed
        if missing:
            raise CatalogError(f"{self.name}: unavailable host features: {sorted(missing)}")
        unconfirmed = set(features) - self.available
        if unconfirmed and not proposal:
            raise CatalogError(
                f"{self.name}: unconfirmed host features: {sorted(unconfirmed)}. "
                "Check the host and report its current features with --available"
            )

    def identity(self):
        return self.observation


class Host:
    def __init__(self, name: str, project: Project, available: list[str] | None = None):
        name = identifier(name)
        if name not in installed():
            raise CatalogError(f"unknown host: {name}")
        try:
            self.adapter = import_module(f"trellis.hosts.{name}.adapter")
        except (ImportError, SyntaxError) as exc:
            raise CatalogError(f"cannot load host {name}: {exc}") from exc

        if getattr(self.adapter, "TRELLIS_API", None) != API_VERSION:
            raise CatalogError(f"{name}: incompatible host API")
        features = set(names(getattr(self.adapter, "FEATURES", []), "host features"))
        features.update(("offline", "local-files"))
        for method, feature in (("spawn", "delegation"), ("control", "control"), ("native_goal", "native-goal")):
            if callable(getattr(self.adapter, method, None)):
                features.add(feature)
            elif feature in features:
                raise CatalogError(f"{name} advertises {feature} without {method}()")
        recovery_actions = getattr(self.adapter, "RECOVERY_ACTIONS", ())
        if not isinstance(recovery_actions, (list, tuple)):
            raise CatalogError(f"{name}: recovery actions must be a list or tuple")
        observe = getattr(self.adapter, "identity", None)
        self.environment = HostEnvironment(
            project=project,
            name=name,
            features=features,
            recovery_actions=names(list(recovery_actions), "recovery actions"),
            available=available,
            observation=observe(os.environ) if observe else {},
        )

    def native_goal(self, action: str, objective: str | None = None) -> dict:
        self.environment.require("native-goal", proposal=True)
        return self.adapter.native_goal(action, objective)

    def spawn(self, request: dict) -> dict:
        self.environment.require("delegation", proposal=True)
        return self.adapter.spawn(request)

    def session(self, session_id: str, action: str, *, recovery: bool = False, **options) -> dict:
        self.environment.require("control", proposal=True)
        if recovery and action not in self.environment.recovery_actions:
            raise ValueError("only recovery actions are available during shutdown")
        return self.adapter.control(session_id, action, **options)
