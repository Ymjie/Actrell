"""Declare actions without wrapping the developer's Python functions."""

import inspect
from dataclasses import dataclass
from typing import Callable

from .contracts import parameters
from .errors import DeclarationError, InvalidState
from .values import canonical, plain


def action(function=None, *, group="通用", read_only=False, available=None, examples=()):
    """Expose a function as an action, optionally guarded by a predicate on state."""
    def decorate(fn):
        if not isinstance(group, str) or not group.strip() or type(read_only) is not bool:
            raise DeclarationError("expected a group name and a boolean read_only flag")
        if available is not None and not callable(available):
            raise DeclarationError("available must be callable")
        fn.__trellis_action__ = (group, read_only, available, plain(examples))
        return fn

    return decorate if function is None else decorate(function)


def collect(*modules):
    """Gather local actions, without implicitly re-exporting imported functions."""
    return tuple(
        fn for module in modules for fn in vars(module).values()
        if inspect.isfunction(fn) and hasattr(fn, "__trellis_action__")
        and fn.__module__ == module.__name__
    )


def query(function, state):
    """Reject writes by validators, context providers and availability predicates."""
    before = canonical(state)
    result = function(state)
    if canonical(state) != before:
        raise InvalidState(f"{function.__name__} modified state during a query")
    return result


@dataclass(frozen=True)
class Action:
    function: Callable
    metadata: dict
    predicate: Callable | None

    @classmethod
    def from_function(cls, fn):
        if not hasattr(fn, "__trellis_action__"):
            raise DeclarationError(f"undeclared action: {fn!r}")
        group, read_only, predicate, examples = fn.__trellis_action__
        description, _, inline = (inspect.getdoc(fn) or "").partition("Example:")
        metadata = {
            "name": fn.__name__, "group": group, "read_only": read_only,
            "description": description.strip(), "params": parameters(fn, with_state=True),
            "examples": examples or [line.strip() for line in inline.splitlines() if line.strip()],
        }
        return cls(fn, metadata, predicate)

    def available(self, state):
        if self.predicate is None:
            return True
        allowed = query(self.predicate, state)
        if type(allowed) is not bool:
            raise InvalidState("availability predicate must return a boolean")
        return allowed
