"""Translate a portable assignment into a host call, then bind the host's real result."""
from __future__ import annotations

from importlib import import_module
from pathlib import Path
from typing import Any

from ..architecture import Application, identifier
from ..catalog import CatalogError
from ..coordination import accept_handoff, check_session, validate_assignment
from ..gateway import resolve, task_id
from ..project import API_VERSION, Project, names


REQUEST_FIELDS = (
    "schema_version", "assignment_id", "architecture", "role", "question", "inputs",
    "constraints", "output_dir", "exclude_sessions", "coordination",
)


def installed() -> list[str]:
    return sorted(path.parent.name for path in Path(__file__).parent.glob("*/adapter.py") if path.is_file())


class Host:
    def __init__(self, name: str, project: Project | None = None, available: list[str] | None = None):
        self.project = project or Project()
        self.name = identifier(name)
        if name not in installed():
            raise CatalogError(f"unknown host: {name}")
        try:
            self.adapter = import_module(f"trellis.hosts.{name}.adapter")
        except (ImportError, SyntaxError) as exc:
            raise CatalogError(f"cannot load host {name}: {exc}") from exc

        if getattr(self.adapter, "TRELLIS_API", 1) != API_VERSION:
            raise CatalogError(f"{name}: incompatible host API")
        features = set(names(getattr(self.adapter, "FEATURES", []), "host features"))
        features.update(("offline", "local-files"))
        for method, feature in (("spawn", "delegation"), ("control", "control"), ("native_goal", "native-goal")):
            if callable(getattr(self.adapter, method, None)):
                features.add(feature)
            elif feature in features:
                raise CatalogError(f"{name} advertises {feature} without {method}()")
        self.supported = features
        self.allowed = features.copy()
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
            "host": self.name, "supported": sorted(self.supported),
            "available": sorted(self.available), "unconfirmed": sorted(self.allowed - self.available),
            "native_tools": {"execution": "host_mediated", "identity": "caller_reported",
                             "availability": "caller_reported" if self.reported else "unknown"},
        }

    def require(self, *features: str, proposal: bool = False) -> None:
        missing = set(features) - self.allowed
        if missing:
            raise CatalogError(f"{self.name}: unavailable host features: {sorted(missing)}")
        unconfirmed = set(features) - self.available
        if unconfirmed and not proposal:
            raise CatalogError(f"{self.name}: unconfirmed host features: {sorted(unconfirmed)}. "
                               "Check the host and report its current features with --available")

    def native_goal(self, action: str, objective: str | None = None) -> dict:
        self.require("native-goal", proposal=True)
        return self.adapter.native_goal(action, objective)

    def spawn(self, request: dict) -> dict:
        self.require("delegation", proposal=True)
        return self.adapter.spawn(request)

    def prepare(self, assignment: dict[str, Any]) -> dict[str, Any]:
        request = {key: assignment[key] for key in REQUEST_FIELDS}
        request.update(host=self.name, task_id=task_id(assignment))
        return {**request, "call": self.spawn(request)}

    def _resolve(self, request: dict[str, Any], action: str) -> tuple[Application, dict[str, Any]]:
        if not isinstance(request, dict) or request.get("host") != self.name:
            raise ValueError("expected a request for this host")
        if not all(key in request for key in REQUEST_FIELDS):
            raise ValueError("incomplete host assignment")
        module, key = resolve(request.get("task_id"), self.project)
        # Restore the driver's context from the registry, never from host-supplied paths.
        context = module.context(key, request["role"])
        context.update({field: request[field] for field in REQUEST_FIELDS})
        context["host"] = self.name
        if "session_id" in request:
            context["session_id"] = request["session_id"]
        validate_assignment(module.application, context)
        self.require(*module.architecture.requires)
        module.architecture.authorize(action, {"identity": "main", "id": "main"}, {"assignments": {}}, assignment=context)
        return module.application, context

    def bind(self, request: dict[str, Any], session_id: str) -> dict[str, Any]:
        self._resolve(request, "bind")
        bound = request.copy()
        bound.pop("call", None)
        bound["session_id"] = check_session(request, session_id)
        return bound

    def control(self, request: dict[str, Any], action: str, **options) -> dict[str, Any]:
        self._resolve(request, "control")
        session_id = check_session(request, request.get("session_id"))
        return self.session(session_id, action, **options)

    def session(self, session_id: str, action: str, **options) -> dict:
        self.require("control", proposal=True)
        control = getattr(self.adapter, "control", None)
        if not callable(control):
            raise ValueError(f"{self.name} does not support session controls")
        return control(session_id, action, **options)

    def handoff(self, request: dict[str, Any], session_id: str, *, summary: str, artifacts=()) -> dict[str, Any]:
        app, context = self._resolve(request, "receive")
        reply = accept_handoff(app, context, session_id, summary=summary, artifacts=artifacts)
        public = {key: value for key, value in reply.items() if key not in ("application", "module", "task")}
        return {**public, "task_id": request["task_id"]}
