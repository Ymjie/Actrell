"""The public kernel interface for collaboration architectures."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, TypedDict

ARCHITECTURE_API = 4

__all__ = ["ARCHITECTURE_API", "Acceptance", "Artifact", "Assignment", "Delivery", "Driver", "Evidence", "Kernel", "Reply"]


@dataclass(frozen=True, slots=True)
class Reply:
    verdict: str
    summary: str
    refs: tuple[str, ...]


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


@dataclass(frozen=True, slots=True)
class Artifact:
    actor: str
    original: bool
    in_stage: bool
    sources: tuple[str, ...]
    digest: str
    format: str


@dataclass(frozen=True, slots=True)
class Evidence:
    criterion: str
    revision: int
    basis: str
    refs: tuple[str, ...]
    receipt: str | None


@dataclass(frozen=True, slots=True)
class Delivery:
    stage_id: str
    status: str
    refs: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Kernel:
    """Read-only facts for the selected stage and queries evaluated by the kernel."""

    work_id: str
    status: str
    outcome: str
    criteria: tuple[str, ...]
    expected: tuple[str, ...]
    constraints: tuple[str, ...]
    next_revision: int
    actor_id: str
    identity: str
    stage_id: str
    features: frozenset[str]
    stage_requirements: frozenset[str]
    assignments: Mapping[str, Assignment]
    artifacts: Mapping[str, Artifact]
    evidence: tuple[Evidence, ...]
    deliveries: Mapping[str, Delivery]
    current: Callable[[Iterable[str]], bool]
    current_evidence: Callable[[str], int | None]


class Acceptance(TypedDict, total=False):
    gaps: list[str]
    evidence: list[int]
    versions: list[str]
    receipts: list[str]
    close: dict[str, str]


class Driver:
    """The kernel binds a fresh view before dispatch and commits state with the work item."""

    kernel: Kernel

    def __init__(self, settings: dict[str, Any]):
        self.settings = settings
        self.state: dict[str, Any] = {}

    def additional_inputs(self, request: Assignment) -> list[str]:
        """References a policy requests for a bound assignment after a coordination action."""
        return []

    def limits(self) -> dict:
        return {}

    def describe_role(self, role: str, identity: str) -> dict:
        """Optional constraints for the assigning session before it prepares an assignment."""
        return {}

    def receive_outputs(self) -> bool:
        """Permit a member to consume references accepted from direct children."""
        return False

    def authorize(self, action: str, details: dict) -> None:
        """Raise ValueError to deny an action. Inputs are detached observations."""

    def observe(self, event: str, details: dict) -> None:
        """React to an activation, assignment, result, or lifecycle transition."""

    def acceptance(
        self, *, phase: str, accepted: frozenset[str], deliver: tuple[str, ...], delivery_ids: tuple[str, ...],
    ) -> Acceptance:
        """Decide acceptance. Optional fields select evidence, versions, receipts and assignments to close."""
        return {}

    def workspace(self, arguments: list[str]) -> dict:
        raise ValueError("this architecture has no shared workspace")

    def commands(self) -> dict[str, Callable[[list[str]], Any]]:
        return {}

    def prepare(self, request: Assignment) -> dict[str, Any]:
        return {}

    def validate(self, request: Assignment, reply: Reply) -> None:
        """Raise ValueError when an architecture-specific constraint fails."""
