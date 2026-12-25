"""Public Python entry point. Handles retain identity and location, never a draft."""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import uuid4

from .architectures import configure, lookup, select
from .binding import Store
from .host_access import HostAccess
from .kernel import WORK_SCHEMA, Command, Field, InvalidRequest, Location, PermissionDenied, Request, execution
from .kernel import Store as DocumentStore
from .kernel.contracts import parse_fields
from .kernel.errors import domain_errors
from .kernel.identity import Actor
from .kernel.interfaces import available, describe_action, overview


SELECTION = {
    "architecture": Field(description="choose a name from discover"),
    "by": Field(choices=("user", "model")),
    "require": Field(repeat=True, description="feature required for this work item"),
    "reason": Field(),
    "outcome": Field(required=True),
}


def activation(model):
    return Command("create", None, {**SELECTION, **model.inputs}, "create a persistent work item")


def validate_option(name, value):
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise InvalidRequest("expected a nonempty string", field=name)


@dataclass(frozen=True, slots=True)
class ExecutionOptions:
    request_id: str | None = None
    expected_revision: int | None = None
    check: bool = False

    def __post_init__(self):
        validate_option("request_id", self.request_id)
        revision = self.expected_revision
        if revision is not None and (type(revision) is not int or revision < 0):
            raise InvalidRequest("expected a nonnegative revision", field="expected_revision")
        if type(self.check) is not bool:
            raise InvalidRequest("expected a boolean", field="check")


def schemas_for(data, actor="main"):
    model = lookup(data["architecture"]["id"])
    identity = "main" if actor == "main" else model.participants(data)[actor]["identity"]
    return {name: spec.describe() for name, spec in model.commands.items()
            if not spec.internal and (spec.public or identity in spec.roles)}


class Runtime:
    def __init__(self, project):
        self.project = project

    def work_help(self, work_id):
        """Read public grammar for help without selecting or initializing a host adapter."""
        location = Location(self.project.state / "work", work_id, str(self.project.root), None)
        return schemas_for(DocumentStore(location).read())

    def host_access(self, work_id, environment, *, parent_id="main", member_key=None, capacity=None):
        self._verify(Actor(environment))
        return HostAccess(environment, work_id, parent_id, member_key, capacity)

    def host_snapshots(self, environment, work_id=None):
        """Correlate native events only with work belonging to this host and project."""
        self._verify(Actor(environment))
        folder = self.project.state / "work"
        ids = [work_id] if work_id else (path.name for path in folder.glob("w-*") if not path.is_symlink())
        for key in ids:
            try:
                work = self.host_access(key, environment)
                snapshot = work.snapshot()
            except (ValueError, OSError):
                continue
            yield work, snapshot

    def _verify(self, actor):
        if not isinstance(actor, Actor):
            raise PermissionDenied("expected an actor")
        if actor.host is not None and getattr(actor.host, "project", None) is not self.project:
            raise PermissionDenied("host belongs to another project")

    def activate(self, request: Request, *, actor: Actor):
        self._verify(actor)
        if actor.host is None:
            raise PermissionDenied("main session required", action="activate")
        if not isinstance(request, Request) or request.action != "activate":
            raise InvalidRequest("expected an activation request", field="action")
        with domain_errors("activate"):
            if not isinstance(request.params, Mapping):
                raise InvalidRequest("expected a mapping", field="params")
            common = {key: value for key, value in request.params.items() if key in SELECTION}
            selection = parse_fields(SELECTION, "activate", common)
            name, by = select(actor.host, selection["architecture"], selection["by"], selection["require"])
            store = Store(actor.host, "w-" + uuid4().hex, capacity=actor.capacity)
            model = lookup(name)
            args = activation(model).normalize(request, None)
            architecture = configure(actor.host, name, by, args)
            host = actor.host
            data = {
                "schema_version": WORK_SCHEMA, "id": store.work_id, "project": str(self.project.root),
                "host": host.name, "host_features": sorted(host.supported),
                "recovery_actions": list(host.recovery_actions), "main_history": [host.identity()],
                "revision": 0, "status": "active", "architecture": architecture,
                "requests": {}, "member_requests": {}, "outcome": args["outcome"].strip(),
                "state": model.initial_state(architecture["settings"], args),
            }
            if initialize := getattr(model, "initialize", None):
                initialize(store, data, args)
            work = store.from_snapshot(data)
            work.changed("activated")
            response = work.response(**overview(work, model.context(work)))
            store.initialize(work, getattr(model, "prepare_workspace", None))
            return response

    def handle(self, work_id: str, *, actor: Actor):
        """Defer reading the work item and checking its credentials until the first request."""
        self._verify(actor)
        return WorkHandle(self, work_id, actor)

    def open(self, work_id: str, *, actor: Actor):
        handle = self.handle(work_id, actor=actor)
        with domain_errors("open"):
            store = handle._store(resuming=True)
            data = store.read()
            if actor.host is not None:
                store.from_snapshot(data)
        return handle


@dataclass(frozen=True, slots=True)
class WorkHandle:
    runtime: Runtime
    work_id: str
    actor: Actor

    def _store(self, revision=None, *, resuming=False):
        return Store(
            self.actor.host, self.work_id, self.actor.assignment_id or "main", revision,
            project=self.runtime.project, member_key=self.actor.member_key, capacity=self.actor.capacity,
            resuming=resuming,
        )

    def execute(self, request: Request, *, options: ExecutionOptions = ExecutionOptions()):
        if not isinstance(request, Request) or not isinstance(options, ExecutionOptions):
            raise InvalidRequest("expected Request and ExecutionOptions")
        with domain_errors(request.action):
            store = self._store(options.expected_revision)
            return execution.execute(store, request, request_id=options.request_id, check=options.check)

    def command_schemas(self):
        store = self._store()
        return schemas_for(store.read(), store.actor)

    def describe(self, name: str | None = None):
        if name is not None and not isinstance(name, str):
            raise InvalidRequest("expected an action name", action="describe", field="name")
        with domain_errors("describe"):
            store = self._store()
            data = store.read()
            model = store.model(data)
            if store.actor != "main" and (status := model.member_snapshot(store, data)):
                return description(status, name, {"context": model.commands["context"].describe()})
            work = store.from_snapshot(data)
            task = model.context(work)
            result = work.response(blocked=task.get("blocked", {}))
            actions = {key: describe_action(work, key, spec, task)
                       for key, spec in available(work, task) if name is None or key == name}
            return description(result, name, actions)


def description(header, name, actions):
    if name is None:
        return {**header, "actions": actions}
    if name not in actions:
        reason = header.get("blocked", {}).get(name, "action unavailable for this actor")
        raise PermissionDenied(reason, action=name)
    return {**header, "action": name, **actions[name]}
