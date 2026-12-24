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
    """Capability and identity facts passed to work item transactions."""

    def __init__(self, *, project, name, features, recovery_actions, observation):
        self.project = project
        self.name = name
        self.supported = features
        self.allowed = features.copy()
        self.recovery_actions = recovery_actions
        self.observation = observation
        configured = self.project.hosts.get(name, {}).get("available")
        if configured is not None:
            self.allowed.intersection_update(names(configured, "available"))

    def describe(self) -> dict:
        """Adapter methods can prepare requests. Only the host observes native tool execution."""
        return {
            "host": self.name,
            "supported": sorted(self.supported),
            "allowed": sorted(self.allowed),
            "native_tools": {
                "execution": "host_mediated",
                "identity": "host_verified" if self.identity().get("verified") else "caller_reported",
                "availability": "host_managed",
            },
        }

    def require(self, *features: str) -> None:
        missing = set(features) - self.allowed
        if missing:
            raise CatalogError(f"{self.name}: unavailable host features: {sorted(missing)}")

    def identity(self):
        return self.observation


class Host:
    def __init__(self, name: str, project: Project):
        name = identifier(name)
        if name not in installed():
            raise CatalogError(f"unknown host: {name}")
        try:
            self.adapter = import_module(f"trellis.hosts.{name}.adapter")
        except (ImportError, SyntaxError) as exc:
            raise CatalogError(f"cannot load host {name}: {exc}") from exc

        api = getattr(self.adapter, "TRELLIS_API", None)
        if type(api) is not int or api != API_VERSION:
            raise CatalogError(f"{name}: incompatible host API")
        features = set(names(getattr(self.adapter, "FEATURES", []), "host features"))
        features.update(("offline", "local-files"))
        for method, feature in (("spawn", "delegation"), ("control", "control"), ("native_sync", "native-sync")):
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
            observation=observe(os.environ) if observe else {},
        )

    def _member_store(self, work_id, load_model, assignment_id, member_key, capacity=None):
        from ..core.state import Store

        if not member_key or assignment_id == "main":
            raise ValueError("member entry required")
        store = Store(None, work_id, load_model, assignment_id, project=self.environment.project,
                      member_key=member_key, capacity=capacity)
        if store.read()["host"] != self.environment.name:
            raise ValueError("work item host mismatch")
        return store

    def member_context(self, work_id, load_model, assignment_id, member_key, *, brief=False, capacity=None, previous=None):
        """Get the same scoped task as a member entry for host-side presentation."""
        from ..core.executor import execute
        from ..core.architectures import Request

        store = self._member_store(work_id, load_model, assignment_id, member_key, capacity)
        return execute(store, Request("context", {"brief": brief, "since": previous}))

    def observe_assignment(self, work_id, load_model, request, *, parent_id="main", member_key=None,
                           request_id=None, check=False):
        """Submit a host observation with the authority of the direct parent."""
        from ..core.executor import execute
        from ..core.state import Store

        if request.action not in ("host:launch", "bind", "receive"):
            raise ValueError("expected a creation, binding or reply observation")
        if parent_id == "main":
            if member_key is not None:
                raise ValueError("member key requires a member parent")
            store = Store(self.environment, work_id, load_model)
        else:
            store = self._member_store(work_id, load_model, parent_id, member_key)
        store.source = "host"
        return execute(store, request, request_id=request_id, check=check)

    def receive_reply(self, work_id, load_model, assignment_id, session_id, turn_id, message, *,
                      parent_id="main", member_key=None, request_id=None, check=False):
        """Record a host turn with the authority of the receiving direct parent."""
        from ..core.architectures import Request

        request = Request("receive", {
            "assignment": assignment_id, "session_id": session_id, "turn_id": turn_id,
            "message": message,
        })
        return self.observe_assignment(work_id, load_model, request, parent_id=parent_id,
                                       member_key=member_key, request_id=request_id, check=check)

    def native_sync(self, action: str, objective: str | None = None) -> dict:
        self.environment.require("native-sync")
        return self.adapter.native_sync(action, objective)

    def spawn(self, request: dict) -> dict:
        self.environment.require("delegation")
        return self.adapter.spawn(request)

    def session(self, session_id: str, action: str, *, recovery: bool = False, **options) -> dict:
        self.environment.require("control")
        if recovery and action not in self.environment.recovery_actions:
            raise ValueError("only recovery actions are available during shutdown")
        return self.adapter.control(session_id, action, **options)
