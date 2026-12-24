"""Translate a portable assignment into a host call, then bind the host's real result."""

from __future__ import annotations

import os
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

from ..capabilities import Request, Runtime
from ..kernel import DeclarationError, identifier, names, read_json, resource
from .member_entry import entry_text

HOST_API = 4

if TYPE_CHECKING:
    from ..project import Project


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

    api_version = HOST_API

    def __init__(self, *, project, name, features, recovery_actions, observation):
        self.project = project
        self.name = name
        self.supported = features
        self.allowed = project.allowed_features(name, features)
        self.recovery_actions = recovery_actions
        self.observation = observation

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
            raise DeclarationError(f"{self.name}: unavailable host features: {sorted(missing)}")

    def identity(self):
        return self.observation


class Host:
    def __init__(self, name: str, project: Project):
        name = identifier(name)
        if name not in installed():
            raise DeclarationError(f"unknown host: {name}")
        try:
            self.adapter = import_module(f"trellis.hosts.{name}.adapter")
        except (ImportError, SyntaxError) as exc:
            raise DeclarationError(f"cannot load host {name}: {exc}") from exc

        api = getattr(self.adapter, "TRELLIS_API", None)
        if type(api) is not int or api != HOST_API:
            raise DeclarationError(f"{name}: incompatible host API")
        self.entry_format = getattr(self.adapter, "ENTRY_FORMAT", "argv")
        if self.entry_format not in ("argv", "text"):
            raise DeclarationError(f"{name}: unknown member entry format")
        features = set(names(getattr(self.adapter, "FEATURES", []), "host features"))
        features.update(("offline", "local-files"))
        for method, feature in (("spawn", "delegation"), ("control", "control"), ("native_sync", "native-sync")):
            if callable(getattr(self.adapter, method, None)):
                features.add(feature)
            elif feature in features:
                raise DeclarationError(f"{name} advertises {feature} without {method}()")
        recovery_actions = getattr(self.adapter, "RECOVERY_ACTIONS", ())
        if not isinstance(recovery_actions, (list, tuple)):
            raise DeclarationError(f"{name}: recovery actions must be a list or tuple")
        observe = getattr(self.adapter, "identity", None)
        self.environment = HostEnvironment(
            project=project,
            name=name,
            features=features,
            recovery_actions=names(list(recovery_actions), "recovery actions"),
            observation=observe(os.environ) if observe else {},
        )

    def member_context(self, work_id, load_model, assignment_id, member_key, *, brief=False, capacity=None, previous=None):
        """Get the same scoped task as a member entry for host-side presentation."""
        if not member_key or assignment_id == "main":
            raise ValueError("member entry required")
        runtime = Runtime(self.environment.project, load_model)
        work = runtime.host_access(work_id, self.environment, parent_id=assignment_id,
                                   member_key=member_key, capacity=capacity)
        return work.execute(Request("context", {"brief": brief, "since": previous}))

    def observe_assignment(self, work_id, load_model, request, *, parent_id="main", member_key=None,
                           request_id=None, check=False):
        """Submit a host observation with the authority of the direct parent."""
        if request.action not in ("host:launch", "bind", "receive"):
            raise ValueError("expected a creation, binding or reply observation")
        runtime = Runtime(self.environment.project, load_model)
        work = runtime.host_access(work_id, self.environment, parent_id=parent_id, member_key=member_key)
        return work.execute(request, request_id=request_id, check=check)

    def receive_reply(self, work_id, load_model, assignment_id, session_id, turn_id, message, *,
                      parent_id="main", member_key=None, request_id=None, check=False):
        """Record a host turn with the authority of the receiving direct parent."""
        request = Request("receive", {
            "assignment": assignment_id, "session_id": session_id, "turn_id": turn_id,
            "message": message,
        })
        return self.observe_assignment(work_id, load_model, request, parent_id=parent_id,
                                       member_key=member_key, request_id=request_id, check=check)

    def proposal(self, operation: dict) -> dict:
        if "session_id" in operation:
            return self.session(**operation)
        return self.native_sync(**operation)

    def native_sync(self, action: str, objective: str | None = None) -> dict:
        self.environment.require("native-sync")
        return self.adapter.native_sync(action, objective)

    def spawn(self, request: dict) -> dict:
        self.environment.require("delegation")
        if self.entry_format == "text" and isinstance(request["entry"], list):
            request = {**request, "entry": entry_text(request["entry"])}
        return self.adapter.spawn(request)

    def session(self, session_id: str, action: str, *, recovery: bool = False, **options) -> dict:
        self.environment.require("control")
        if recovery and action not in self.environment.recovery_actions:
            raise ValueError("only recovery actions are available during shutdown")
        return self.adapter.control(session_id, action, **options)
