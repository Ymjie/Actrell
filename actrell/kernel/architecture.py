"""A registered Python architecture and its public contracts."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass

from .contracts import contract, parameters, template
from .errors import DeclarationError, InvalidRequest, InvalidState
from .interfaces import Action, collect, query
from .values import plain


def startup_fields(module):
    inputs = parameters(module.initial_state)
    additions = getattr(module, "input_fields", {})
    if not isinstance(additions, dict):
        raise DeclarationError("input_fields must be a mapping")
    for key, extra in additions.items():
        if (key not in inputs or not isinstance(extra, dict)
                or extra.keys() & {"type", "default", "required", "anyOf"}):
            raise DeclarationError(f"invalid input field {key}")
        inputs[key].update(extra)
    return contract(inputs)


HOOKS = {"context": 1, "validate": 1, "completion": 1, "proposals": 1, "references": 1,
         "advance": 2, "prepare": 2, "work_current": 2, "receive": 3, "rejected": 3, "visible": 3}


def check_hooks(module):
    for name, count in HOOKS.items():
        fn = getattr(module, name, None)
        if fn is None:
            continue
        if (not callable(fn) or inspect.iscoroutinefunction(fn) or inspect.isgeneratorfunction(fn)
                or inspect.isasyncgenfunction(fn)):
            raise DeclarationError(f"{name} must be synchronous")
        try:
            inspect.signature(fn).bind(*([None] * count))
        except TypeError as error:
            raise DeclarationError(f"{name} must accept {count} positional arguments") from error


@dataclass(frozen=True)
class Architecture:
    name: str
    version: str
    description: str
    instructions: str
    initial_state: Callable
    inputs: dict
    actions: dict[str, Action]
    context: Callable | None
    validate: Callable | None
    hooks: object

    @classmethod
    def load(cls, module):
        for field in ("name", "version", "description"):
            value = getattr(module, field, None)
            if not isinstance(value, str) or not value.strip():
                raise DeclarationError(f"missing or invalid {field}")
        instructions = getattr(module, "instructions", "")
        if not isinstance(instructions, str):
            raise DeclarationError("instructions must be text")
        initialize = getattr(module, "initial_state", None)
        if not callable(initialize):
            raise DeclarationError("expected initial_state")
        inputs = startup_fields(module)
        check_hooks(module)
        context = getattr(module, "context", None)
        validate = getattr(module, "validate", None)
        functions = module.actions if hasattr(module, "actions") else collect(module)
        actions = {}
        for fn in functions:
            spec = Action.from_function(fn)
            if fn.__name__ in actions:
                raise DeclarationError(f"duplicate action: {fn.__name__}")
            actions[fn.__name__] = spec
        if not actions and not any(hasattr(module, k) for k in ("advance", "proposals", "completion")):
            raise DeclarationError("declare work or a completion condition")
        return cls(module.name, module.version, module.description, instructions,
                   initialize, inputs, actions, context, validate, module)

    @property
    def identity(self):
        return {"name": self.name, "version": self.version}

    def describe(self):
        return {
            **self.identity, "description": self.description, "instructions": self.instructions,
            "inputs": plain(self.inputs), "template": template(self.inputs),
        }

    def check(self, state):
        if self.validate is not None and query(self.validate, state) is False:
            raise InvalidState("state validation failed")

    def action(self, name):
        if not isinstance(name, str) or name not in self.actions:
            raise InvalidRequest(f"unknown action: {name}")
        return self.actions[name]
