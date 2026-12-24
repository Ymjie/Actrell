"""Public, host-independent contract for collaboration architectures."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, TypedDict

ARCHITECTURE_API = 5
State = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class RawReply:
    reply_id: str
    assignment_id: str
    session_id: str
    turn_id: str
    message: str
    inputs: tuple[str, ...]
    source: str
    stage_id: str
    revision: int
    late: bool


@dataclass(frozen=True, slots=True)
class Reply:
    verdict: str
    summary: str
    refs: tuple[str, ...]
    reply_id: str | None = None


@dataclass(frozen=True, slots=True)
class Assignment:
    id: str
    stage_id: str
    parent: str
    role: str
    identity: str
    responsibility: str
    question: str
    constraints: tuple[str, ...]
    inputs: tuple[str, ...]
    supersede: tuple[str, ...]
    writable: bool
    status: str
    session_id: str | None
    thread_id: str | None
    reply: Reply | None
    task_key: str | None
    outputs: tuple[Mapping[str, str], ...]
    verification: str | None


@dataclass(frozen=True, slots=True)
class Artifact:
    actor: str
    original: bool
    in_stage: bool
    sources: tuple[str, ...]
    digest: str
    format: str
    previous: str | None
    stage_id: str


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    criterion: str | None
    revision: int
    basis: str
    refs: tuple[str, ...]
    receipt: str | None
    actor: str
    stage_id: str


@dataclass(frozen=True, slots=True)
class Delivery:
    stage_id: str
    status: str
    refs: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Kernel:
    """Facts for one evaluation. State is the snapshot before the request."""

    work_id: str
    status: str
    outcome: str
    criteria: tuple[str, ...]
    user_criteria: tuple[str, ...]
    expected: tuple[str, ...]
    constraints: tuple[str, ...]
    next_revision: int
    actor_id: str
    identity: str
    stage_id: str
    instance_id: str
    uses: frozenset[str]
    features: frozenset[str]
    stage_requirements: frozenset[str]
    work_requirements: frozenset[str]
    permissions: frozenset[str]
    delivery_required: bool
    host_features: frozenset[str]
    remaining_depth: int | None
    remaining_slots: int | None
    settings: State
    state: State
    assignments: Mapping[str, Assignment]
    replies: Mapping[str, RawReply] = field(default_factory=dict)
    artifacts: Mapping[str, Artifact]
    evidence: Sequence[Evidence]
    deliveries: Mapping[str, Delivery]
    current: Callable[[Iterable[str]], bool]
    accepted: Callable[[str], bool]
    version_issue: Callable[[str], str | None]
    valid_evidence: Callable[[str], bool]
    evidence_issue: Callable[[str], str | None]
    accepted_refs: Callable[[str], tuple[str, ...]]
    accepted_receipt: Callable[[str], bool]

    def related_assignments(self, assignment_id: str, *, binding: Request | None = None) -> frozenset[str]:
        """Other assignments of the current or proposed executor, across stages."""
        item = self.assignments[assignment_id]
        if binding is None:
            session, thread = item.session_id, item.thread_id
        else:
            if binding.action != "bind" or binding.params["assignment"] != assignment_id:
                raise ValueError("expected a binding for this assignment")
            session, thread = binding.params["session_id"], binding.params.get("thread_id")
        return frozenset(
            key for key, other in self.assignments.items()
            if key != assignment_id and (
                (session and other.session_id == session) or (thread and other.thread_id == thread)
            )
        )


@dataclass(frozen=True, slots=True)
class Request:
    action: str
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class GrantInputs:
    assignment_id: str
    refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CloseAssignment:
    assignment_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class Decision:
    result: Any = field(default_factory=dict)
    operations: tuple[GrantInputs | CloseAssignment, ...] = ()
    denial: str | None = None


@dataclass(frozen=True, slots=True)
class Change:
    event: str
    details: Mapping[str, Any]
    observe: bool = True


@dataclass(frozen=True, slots=True)
class Selection:
    phase: str
    deliver: tuple[str, ...] = ()
    delivery_ids: tuple[str, ...] = ()


class Guidance(TypedDict, total=False):
    actions: list[str]
    steps: list[str]
    wait: str
    reply: str
    role_constraints: dict[str, Any]
    limits: dict[str, Any]


class Acceptance(TypedDict, total=False):
    gaps: list[str]
    evidence: list[str]
    versions: list[str]
    receipts: list[str]


class Driver:
    """Implement only the desired methods. Each call may be evaluated again."""

    def guidance(self, view: Kernel) -> Guidance:
        return {}

    def decide(self, view: Kernel, request: Request) -> Decision:
        return Decision()

    def observe(self, view: Kernel, changes: tuple[Change, ...]) -> State:
        return view.state

    def acceptance(self, view: Kernel, selection: Selection) -> Acceptance:
        return {}
