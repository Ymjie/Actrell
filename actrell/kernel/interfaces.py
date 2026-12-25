"""Declare actions without wrapping the developer's Python functions."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass

from .contracts import parameters
from .errors import DeclarationError, InvalidState
from .values import canonical, plain


def action(function=None, *, group="通用", read_only=False, available=None, examples=()):
    """Expose a function as an action, optionally guarded by a predicate on state."""
    def decorate(fn):
        if not isinstance(group, str) or not group.strip() or type(read_only) is not bool:
            raise DeclarationError("expected a group name and a boolean read_only flag")
        fn.__actrell_action__ = (group, read_only, available, examples)
        return fn

    return decorate if function is None else decorate(function)


def collect(*modules):
    """Gather local actions, without implicitly re-exporting imported functions."""
    return tuple(
        fn for module in modules for fn in vars(module).values()
        if inspect.isfunction(fn) and hasattr(fn, "__actrell_action__")
        and fn.__module__ == getattr(module, "__name__", fn.__module__)
    )


def query(function, state):
    """Reject writes by validators, context providers and availability predicates."""
    before = canonical(state)
    result = function(state)
    if canonical(plain(state)) != before:
        raise InvalidState(f"{function.__name__} modified state during a query")
    return result


@dataclass(frozen=True)
class Action:
    function: Callable
    metadata: dict
    predicate: Callable | None
    examples: list | Callable

    @classmethod
    def from_function(cls, fn):
        if not hasattr(fn, "__actrell_action__"):
            raise DeclarationError(f"undeclared action: {fn!r}")
        group, read_only, predicate, examples = fn.__actrell_action__
        description, _, inline = (inspect.getdoc(fn) or "").partition("Example:")
        if predicate is not None and parameters(predicate, with_state=True):
            raise DeclarationError("available must accept only state")
        if callable(examples):
            if parameters(examples, with_state=True):
                raise DeclarationError("examples must accept only state")
        else:
            examples = plain(examples) or [line.strip() for line in inline.splitlines() if line.strip()]
        metadata = {
            "name": fn.__name__, "group": group, "read_only": read_only,
            "description": description.strip(), "params": parameters(fn, with_state=True),
        }
        return cls(fn, metadata, predicate, examples)

    def describe(self, state):
        examples = query(self.examples, state) if callable(self.examples) else self.examples
        if not isinstance(examples, list):
            raise InvalidState("expected a list of examples")
        return plain({**self.metadata, "examples": examples})

    def available(self, state):
        if self.predicate is None:
            return True
        allowed = query(self.predicate, state)
        if type(allowed) is not bool:
            raise InvalidState("availability predicate must return a boolean")
        return allowed
