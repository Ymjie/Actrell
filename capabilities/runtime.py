"""Public Python entry point. Handles retain identity and location, never a draft."""

from dataclasses import dataclass

from .delegation.identity import Actor

from ..kernel.runtime import request_contract
from . import executor
from .delegation.context import context
from .architectures import Request
from ..kernel.capabilities import require_capability
from ..kernel.errors import InvalidRequest, PermissionDenied, domain_errors
from .requests import ACTIONS, REGISTRY, contract
from .state import Store


def validate_option(name, value):
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise InvalidRequest("expected a nonempty string", field=name)


@dataclass(frozen=True, slots=True)
class ExecutionOptions:
    request_id: str | None = None
    expected_revision: int | None = None
    stage: str | None = None
    check: bool = False
    instance_id: str | None = None

    def __post_init__(self):
        for name in ("request_id", "stage", "instance_id"):
            validate_option(name, getattr(self, name))
        revision = self.expected_revision
        if revision is not None and (type(revision) is not int or revision < 0):
            raise InvalidRequest("expected a nonnegative revision", field="expected_revision")
        if type(self.check) is not bool:
            raise InvalidRequest("expected a boolean", field="check")


class Runtime:
    def __init__(self, project, load_model):
        self.project = project
        self.load_model = load_model

    @staticmethod
    def permissions(extensions=()):
        """Assignable actions, operations and grants provided by installed capabilities."""
        return REGISTRY.permissions.union(REGISTRY.extension_name(key) for key in extensions)

    @staticmethod
    def extension_namespace():
        return REGISTRY.namespace

    @staticmethod
    def action_schemas():
        """Public declarations independent of the availability of a particular request."""
        return {name: spec.describe() for name, spec in REGISTRY.actions.items() if not spec.access.internal}

    def host_access(self, work_id, environment, *, parent_id="main", member_key=None, capacity=None):
        self._verify(Actor(environment))
        return HostAccess(environment, work_id, self.load_model, parent_id, member_key, capacity)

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
        return executor.activate(actor.host, request, self.load_model, capacity=actor.capacity)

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
            self.actor.host, self.work_id, self.runtime.load_model, self.actor.assignment_id or "main", revision,
            project=self.runtime.project, member_key=self.actor.member_key, capacity=self.actor.capacity,
            resuming=resuming,
        )

    def execute(self, request: Request, *, options: ExecutionOptions = ExecutionOptions()):
        if not isinstance(request, Request) or not isinstance(options, ExecutionOptions):
            raise InvalidRequest("expected Request and ExecutionOptions")
        with domain_errors(request.action):
            store = self._store(options.expected_revision, resuming=request.action == "resume")
            result = executor.execute(store, request, request_id=options.request_id, check=options.check,
                                      stage=options.stage, instance=options.instance_id)
            if request.action == "delegate" and not options.check:
                result["member_key"] = store.entry_key(result["assignment"]["assignment_id"])
            return result

    def extension_schema(self, name: str, *, stage: str | None = None):
        """Read declared fields without running guidance or excluding replayable writes."""
        if not isinstance(name, str) or not name:
            raise InvalidRequest("expected an extension name", field="name")
        action = REGISTRY.extension_name(name)
        with domain_errors(action):
            validate_option("stage", stage)
            work = self._store().load()
            spec = request_contract(work, action, stage)
            return {"action": action, "instance_id": work.stage["instance_id"], **spec.describe()}

    def describe(self, name: str | None = None):
        if name is not None and not isinstance(name, str):
            raise InvalidRequest("expected an action name", action="describe", field="name")
        with domain_errors("describe"):
            return self._describe(name)

    def _describe(self, name):
        store = self._store()
        data = store.read()
        if store.actor != "main" and (status := executor.member_snapshot(store, data)):
            if name not in (None, "context"):
                raise PermissionDenied("only context is available", action=name)
            item = data["extensions"]["delegation"]["assignments"][store.actor]
            return description({**status, "instance_id": item["instance_id"]}, name,
                               {"context": ACTIONS["context"].describe()})
        work = store.from_snapshot(data)
        if name is not None:
            require_capability(work, name, work.registry.rule(name).use)
        task = context(work)
        result = work.response(instance_id=work.stage["instance_id"], blocked=task["blocked"], uses=work.stage["uses"])
        actions = {}
        queries = [key for key, spec in work.registry.actions.items()
                   if spec.mode == "read" and spec.access.public and not spec.access.internal]
        for action in (*queries, *task["actions"]):
            if name is not None and action != name:
                continue
            if (capability := work.registry.rule(action).use) and capability not in work.uses:
                continue
            item = contract(work.model, action).describe()
            for key, _ in work.registry.disabled_fields(work.uses, action):
                del item["params"][key]
            if work.assignment and "stage" in item["options"]:
                item["options"].remove("stage")
            if work.assignment and action == "status":
                item["params"] = {}
            item["missing"] = task["missing"].get(action, [])
            if targets := task.get("targets", {}).get(action):
                item["targets"] = targets
                if extra := task.get("missing_by_target", {}).get(action):
                    item["missing_by_target"] = extra
            if action == "publish" and work.assignment:
                if "publication" in task:
                    item["publication"] = task["publication"]
                item["source_choices"] = task.get("source_choices", [])
            if action == "delegate":
                item["roles"] = task["roles"]
            actions[action] = item
        return description(result, name, actions)


def description(header, name, actions):
    if name is None:
        return {**header, "actions": actions}
    if name not in actions:
        reason = header.get("blocked", {}).get(name, "action unavailable for this actor")
        raise PermissionDenied(reason, action=name)
    return {**header, "action": name, **actions[name]}


class HostAccess:
    """Restrict host-originated observations to the authenticated parent."""

    def __init__(self, environment, work_id, load_model, actor="main", key=None, capacity=None):
        if actor == "main" and key is not None:
            raise ValueError("member key requires a member parent")
        if actor != "main" and not key:
            raise ValueError("member entry required")
        self.work_id = work_id
        self._store = Store(environment if actor == "main" else None, work_id, load_model, actor,
                            project=environment.project, member_key=key, capacity=capacity, source="host")
        if actor != "main" and self._store.read()["host"] != environment.name:
            raise ValueError("work item host mismatch")

    def snapshot(self):
        if self._store.actor != "main":
            raise PermissionDenied("main session required")
        data = self._store.read()
        team = data["extensions"]["delegation"]
        fields = ("assignment_id", "parent", "status", "launch", "session_id", "thread_id", "bound_revision")
        assignments = {}
        for key, item in team["assignments"].items():
            record = {name: item[name] for name in fields if name in item}
            record["can_receive"] = "replies" in data["stages"][item["stage"]]["uses"]
            assignments[key] = record
        active = data["status"] not in ("complete", "cancelled") or any(
            item.get("host_cleanup") == "pending" for item in team["assignments"].values()
        )
        return {"assignments": assignments, "active": active,
                "main_threads": [main.get("thread_id") for main in team["main_history"]]}

    def entry_key(self, actor):
        if self._store.actor != "main":
            raise PermissionDenied("main session required")
        return self._store.entry_key(actor)

    def execute(self, request, *, request_id=None, check=False):
        if request.action not in ("status", "context", "host:launch", "bind", "receive"):
            raise ValueError("unsupported observation")
        return executor.execute(self._store, request, request_id=request_id, check=check)
