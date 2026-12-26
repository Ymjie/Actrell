"""A registered Python architecture and its public contracts."""

from collections.abc import Callable
from dataclasses import dataclass

from .contracts import contract, parameters, template
from .errors import DeclarationError, InvalidRequest, InvalidState
from .interfaces import Action, collect, query
from .values import plain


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
        inputs = parameters(initialize)
        for key, additions in getattr(module, "input_fields", {}).items():
            if key not in inputs or additions.keys() & {"type", "default", "required", "anyOf"}:
                raise DeclarationError(f"invalid input field {key}")
            inputs[key].update(additions)
        inputs = contract(inputs)
        context = getattr(module, "context", None)
        validate = getattr(module, "validate", None)
        for callback in (context, validate, *(getattr(module, k, None) for k in ("completion", "proposals", "references"))):
            if callback is not None and parameters(callback, with_state=True):
                raise DeclarationError("context and validate accept only state")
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

    def available(self, state):
        return {name: spec for name, spec in self.actions.items() if spec.available(state)}
