"""Read-only architecture views, scoped to one actor, instance and draft."""

from ..kernel.values import freeze, plain
import sys
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from io import StringIO
from threading import Lock, get_ident
from types import MappingProxyType

from .evidence import facts
from .delegation.identity import remaining_capacity
from .architectures import Artifact, Assignment, Decision, Delivery, Driver, Evidence, Kernel, RawReply, Reply, Request
from ..kernel.errors import PermissionDenied


class _DriverOutput:
    """Route concurrent driver writes independently while other threads keep their stream."""

    lock = Lock()

    def __init__(self, stream):
        self.stream = stream
        self.captures = {}

    def __getattr__(self, name):
        return getattr(self.captures.get(get_ident(), self.stream), name)


@contextmanager
def structured_output():
    thread = get_ident()
    output = StringIO()
    with _DriverOutput.lock:
        if not isinstance(sys.stdout, _DriverOutput):
            sys.stdout = _DriverOutput(sys.stdout)
        router = sys.stdout
        previous = router.captures.get(thread)
        router.captures[thread] = output
    try:
        yield
        if output.tell():
            raise ValueError("return structured architecture results instead of printing")
    finally:
        with _DriverOutput.lock:
            if previous is None:
                del router.captures[thread]
            else:
                router.captures[thread] = previous
            if not router.captures and sys.stdout is router:
                sys.stdout = router.stream


class Index(Mapping):
    def __init__(self, records, project):
        self._records = records
        self._project = project
        self._cache = {}

    def __len__(self):
        return len(self._records)

    def __iter__(self):
        return iter(self._records)

    def __getitem__(self, key):
        if key not in self._cache:
            self._cache[key] = self._project(self._records[key])
        return self._cache[key]


class EvidenceList(Sequence):
    def __init__(self, records):
        self._records = records

    def __len__(self):
        return len(self._records)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(len(self))))
        item = self._records[index]
        return Evidence(
            item["evidence_id"], item["criterion"], item["revision"], item["basis"], tuple(item["refs"]),
            item["receipt"], item["actor"], item["stage"],
        )


def assignment_view(item):
    reply = item.get("reply")
    if reply:
        reply = Reply(reply["verdict"], reply["summary"], tuple(reply["artifacts"]), reply.get("reply_id"))
    return Assignment(
        id=item["assignment_id"], stage_id=item["stage"], parent=item["parent"], role=item["role"],
        identity=item["identity"], responsibility=item["responsibility"], question=item["question"],
        constraints=tuple(item["constraints"]), inputs=tuple(item["inputs"]), supersede=tuple(item["supersede"]),
        writable=bool(item["output_dir"]), status=item["status"], session_id=item.get("session_id"),
        thread_id=item.get("thread_id"), reply=reply,
        task_key=item["task_key"], outputs=freeze(item["outputs"]), verification=item.get("verification"),
    )


def kernel_view(work):
    data, stage = work.data, work.stage
    versions = data["extensions"]["provenance"]["artifacts"] if "provenance" in work.uses else {}
    originals = data["extensions"]["delegation"]["replies"] if "replies" in work.uses else {}
    deliveries = data["extensions"]["delivery"]["deliveries"] if "delivery" in work.uses else {}
    evidence = data["extensions"]["evidence"]["evidence"] if "evidence" in work.uses else ()

    def artifact(item):
        return Artifact(
            item["actor"], item["original"], work.artifacts.in_stage(item), tuple(item["sources"]),
            item["digest"], item["format"], item["previous"], item["stage"],
        )

    def delivery(item):
        return Delivery(item["stage"], item["status"], tuple(item["files"]))

    def raw_reply(item):
        return RawReply(item["reply_id"], item["assignment_id"], item["session_id"], item["turn_id"],
                        item["message"], tuple(item["inputs"]), item["source"], item["stage"],
                        item["revision"], item["late"])

    by_id = None

    def evidence_issue(key):
        nonlocal by_id
        if by_id is None:
            by_id = {item["evidence_id"]: item for item in evidence}
        return facts.evidence_issue(work, by_id.get(key))

    def accepted(ref):
        item = versions.get(ref)
        return item is not None and work.artifacts.received(item) and not work.artifacts.stale([ref])

    return Kernel(
        work_id=data["id"], status=data["status"], outcome=data["extensions"]["delegation"]["outcome"], criteria=tuple(work.criteria),
        user_criteria=tuple(data["extensions"]["evidence"]["criteria"]), expected=tuple(data["extensions"]["provenance"]["expected"]), constraints=tuple(data["extensions"]["delegation"]["constraints"]),
        next_revision=work.base_revision + 1, actor_id=work.actor["id"], identity=work.actor["identity"],
        stage_id=stage["id"], instance_id=stage["instance_id"], uses=work.uses, features=frozenset(stage["features"]),
        stage_requirements=frozenset(stage["stage_requirements"]), host_features=frozenset(work.host.allowed),
        work_requirements=frozenset(stage["work_requirements"]), permissions=frozenset(work.permissions),
        delivery_required=bool(data["extensions"]["delivery"]["delivery_dir"]),
        remaining_slots=remaining_capacity(work, "remaining_slots"), remaining_depth=remaining_capacity(work, "remaining_depth"),
        settings=freeze(stage["settings"]), state=freeze(work.states[stage["id"]]),
        assignments=MappingProxyType(Index(data["extensions"]["delegation"]["assignments"], assignment_view)),
        replies=MappingProxyType(Index(originals, raw_reply)),
        artifacts=MappingProxyType(Index(versions, artifact)),
        deliveries=MappingProxyType(Index(deliveries, delivery)), evidence=EvidenceList(evidence),
        current=lambda refs: not work.artifacts.stale(refs), accepted=accepted,
        version_issue=lambda ref: work.artifacts.issue([ref]),
        valid_evidence=lambda key: evidence_issue(key) is None, evidence_issue=evidence_issue,
        accepted_refs=lambda key: facts.accepted_refs(work, key),
        accepted_receipt=lambda key: facts.accepted_receipt(work, key),
    )


def invoke(work, method, *args):
    driver = work.model.driver
    if driver is None or getattr(driver, method) is getattr(Driver, method):
        return None
    if work.view is None:
        work.view = kernel_view(work)
    try:
        with structured_output():
            result = getattr(driver(), method)(work.view, *args)
    except (TypeError, KeyError, AttributeError, IndexError) as exc:
        raise ValueError(f"{work.model.name}.{method}: {exc}") from exc
    if method == "decide":
        if not isinstance(result, Decision):
            raise ValueError("decide must return a Decision")
        return result
    if not isinstance(result, Mapping):
        raise ValueError(f"{method} must return an object")
    return plain(result)


def decide(work, request):
    if work.model.driver is None:
        return Decision()
    result = invoke(work, "decide", Request(request.action, freeze(request.params))) or Decision()
    if result.denial is not None:
        raise PermissionDenied(result.denial)
    if not isinstance(result.operations, (tuple, list)):
        raise ValueError("expected an operation sequence")
    return Decision(plain(result.result), tuple(result.operations))


def observe(work):
    """Reduce each affected instance once before entering the commit lock."""
    current = work.stage
    for key, changes in work.changes.items():
        changes = tuple(change for change in changes if change.observe)
        if not changes:
            continue
        if work.stage["id"] != key:
            work.attach(work.data["stages"][key])
        state = invoke(work, "observe", tuple(changes))
        if state is not None:
            work.snapshots[key] = state
            work.states[key] = state
            work.view = None
    if work.stage is not current:
        work.attach(current)
