"""Immutable values across the policy boundary."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

State = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Actor:
    id: str
    identity: str
    primary: bool = False
    features: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class Request:
    action: str
    params: State = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Operation:
    capability: str
    op: str
    payload: State


@dataclass(frozen=True, slots=True)
class Decision:
    result: Any = field(default_factory=dict)
    operations: tuple[Operation, ...] = ()
    denial: str | None = None


@dataclass(frozen=True, slots=True)
class Change:
    event: str
    details: State
    observe: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class Kernel:
    work_id: str
    status: str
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
    settings: State
    state: State
    ext: Callable[[str], Any]
    query: Callable[..., Any]


class Driver:
    def guidance(self, view: Kernel) -> State:
        return {}

    def decide(self, view: Kernel, request: Request) -> Decision:
        return Decision()

    def observe(self, view: Kernel, changes: tuple[Change, ...]) -> State:
        return view.state


class Definition(Protocol):
    name: str
    version: str
    settings: State
    uses: Sequence[str]
    actions: Mapping[str, State]
    permissions: Mapping[str, Sequence[str]]
    driver: type[Driver] | None


@dataclass(frozen=True, slots=True)
class Route:
    permission: str | None = None
    cleanup: bool = False
    skip_policy: bool = False


@dataclass(frozen=True, slots=True)
class Plan:
    details: State
    context: Any = None


@dataclass(frozen=True, slots=True)
class ActionCall:
    action: str
    params: State
    mode: str
    request_id: str | None = None
    stage: str | None = None
    context: Any = None
    result: Any = None
