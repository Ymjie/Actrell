"""Public Python entry point. Handles retain identity and location, never a draft."""

from dataclasses import dataclass
from uuid import uuid4

from .architectures import lookup, select
from .binding import Store
from .host_access import HostAccess
from .kernel.errors import InvalidRequest, PermissionDenied, domain_errors
from .kernel.store import Location
from .kernel.store import Store as DocumentStore
from .kernel.values import distinct
from .lib import execution, standard, work
from .lib.commands import Request
from .lib.coordination import member_snapshot
from .lib.identity import Actor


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


def schemas_for(data, stage, action=None, assignment=None):
    target = execution.target_stage(data, stage, action, assignment)
    model = lookup(target["model"])
    return {name: {**spec.describe(), "instance_id": target["instance_id"]}
            for name, spec in model.commands.items() if not spec.internal and (not stage or spec.history)}


class Runtime:
    def __init__(self, project):
        self.project = project

    def work_help(self, work_id, stage=None):
        """Read public grammar for help without selecting or initializing a host adapter."""
        location = Location(self.project.state / "work", work_id, str(self.project.root), None)
        return schemas_for(DocumentStore(location).read(), stage)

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
            args = standard.ACTIVATE.normalize(request, None)
            name, by = select(actor.host, args["architecture"], args["by"], [*args["require"], *args["stage_require"]])
            store = Store(actor.host, "w-" + uuid4().hex, capacity=actor.capacity)
            stage, state = store.new_stage(
                name, by, args["name"] or name, args["reason"] or by, 1,
                distinct(args["require"]), args["stage_require"], [],
            )
            return work.create(store, stage, state, args)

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
            store = self._store(options.expected_revision, resuming=request.action == "resume")
            result = execution.execute(store, request, request_id=options.request_id, check=options.check,
                                       stage=options.stage, instance=options.instance_id)
            if request.action == "delegate" and not options.check:
                result["member_key"] = store.entry_key(result["assignment"]["assignment_id"])
            return result

    def command_schemas(self, *, stage=None, action=None, assignment=None):
        """Bind help and argument parsing to the requested instance, including historical reads."""
        if stage and self.actor.assignment_id:
            raise PermissionDenied("stage inspection requires the main session")
        return schemas_for(self._store().read(), stage, action, assignment)

    def describe(self, name: str | None = None):
        if name is not None and not isinstance(name, str):
            raise InvalidRequest("expected an action name", action="describe", field="name")
        with domain_errors("describe"):
            return self._describe(name)

    def _describe(self, name):
        store = self._store()
        data = store.read()
        if store.actor != "main" and (status := member_snapshot(store, data)):
            if name not in (None, "context"):
                raise PermissionDenied("only context is available", action=name)
            item = data["assignments"][store.actor]
            return description({**status, "instance_id": item["instance_id"]}, name,
                               {"context": standard.CONTEXT.describe()})
        work = store.from_snapshot(data)
        task = work.model.context(work)
        result = work.response(instance_id=work.stage["instance_id"], blocked=task["blocked"])
        actions = {}
        queries = [key for key, spec in work.model.commands.items() if spec.public]
        for action in (*queries, *task["actions"]):
            if name is None or name == action:
                actions[action] = describe_action(work, action, task)
        return description(result, name, actions)


def describe_action(work, action, task):
    item = work.model.commands[action].describe()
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
    return item


def description(header, name, actions):
    if name is None:
        return {**header, "actions": actions}
    if name not in actions:
        reason = header.get("blocked", {}).get(name, "action unavailable for this actor")
        raise PermissionDenied(reason, action=name)
    return {**header, "action": name, **actions[name]}
