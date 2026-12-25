"""Bind ordinary architecture definitions to isolated sections of one state draft."""

from dataclasses import dataclass, field
from functools import wraps
from types import SimpleNamespace
from typing import Callable

from .kernel.architecture import Architecture
from .kernel.contracts import parameters, parse
from .kernel.errors import DeclarationError, InvalidState
from .kernel.interfaces import Action, action, collect, query
from .kernel.values import plain


@dataclass(frozen=True)
class Part:
    """Pin a definition and optionally select local actions and their public names."""

    module: object
    version: str
    exports: dict[str, str] | None = None
    guards: dict[str, Callable] = field(default_factory=dict)
    writable: Callable | None = None
    instructions: str | None = None


def load(module, parents=()):
    composition = getattr(module, "composition", None)
    if composition is None:
        return Architecture.load(module)
    if not isinstance(composition, Composition):
        raise DeclarationError("expected a Composition")
    if id(module) in parents:
        raise DeclarationError(f"cyclic composition: {module.name}")
    for field_name in ("name", "version", "description", "initial_state"):
        if not hasattr(module, field_name):
            raise DeclarationError(f"missing {field_name}")
    parameters(module.initial_state)
    if hasattr(module, "validate") and parameters(module.validate, with_state=True):
        raise DeclarationError("validate accepts only state")
    return composition.bind(module, (*parents, id(module)))


def _guard(predicate, state):
    result = query(predicate, state)
    if type(result) is not bool:
        raise InvalidState("composition guard must return a boolean")
    return result


def _bind_action(key, name, spec, part):
    guard = part.guards.get(spec.function.__name__)
    writable = None if spec.metadata["read_only"] else part.writable

    def available(state):
        return (spec.available(state[key])
                and (writable is None or _guard(writable, state))
                and (guard is None or _guard(guard, state)))

    def examples(state):
        return spec.describe(state[key])["examples"]

    @wraps(spec.function)
    def invoke(state, /, **params):
        return spec.function(state[key], **params)

    invoke.__name__ = name
    return action(invoke, group=spec.metadata["group"], read_only=spec.metadata["read_only"],
                  available=available, examples=examples)


def guard_writes(module, predicate):
    """Reuse actions against a shared state with an extra lifecycle condition."""
    def guarded(fn):
        spec = Action.from_function(fn)
        if spec.metadata["read_only"]:
            return fn

        @wraps(fn)
        def invoke(*args, **kwargs):
            return fn(*args, **kwargs)

        def available(state):
            return _guard(predicate, state) and spec.available(state)

        return action(invoke, group=spec.metadata["group"], available=available, examples=spec.examples)

    return tuple(guarded(fn) for fn in collect(module))


class Composition:
    """A module's initial_state maps each part name to its startup arguments."""

    def __init__(self, **parts: Part):
        if not parts or any(not key.isidentifier() or not isinstance(part, Part)
                            for key, part in parts.items()):
            raise DeclarationError("expected named parts")
        self.parts = parts
        self._exports = {}

    def call(self, state, name, /, **params):
        """Invoke an exported action inside a parent action's current transaction."""
        spec = self._exports.get(name)
        if spec is None:
            raise DeclarationError(f"unknown exported action: {name}")
        if not spec.available(state):
            raise InvalidState(f"action unavailable: {name}")
        args = parse(spec.metadata["params"], params)
        if spec.metadata["read_only"]:
            return query(lambda draft: spec.function(draft, **args), state)
        return spec.function(state, **args)

    def bind(self, module, parents):
        models = {}
        functions = []
        guidance = []
        for key, part in self.parts.items():
            model = load(part.module, parents)
            if model.version != part.version:
                raise DeclarationError(f"{key} requires {model.name} {part.version}, found {model.version}")
            models[key] = model
            exports = part.exports
            if exports is None:
                exports = {local: f"{key}.{local}" for local in model.actions}
            if not part.guards.keys() <= exports.keys() or not exports.keys() <= model.actions.keys():
                raise DeclarationError(f"unknown action in exports or guards for {key}")
            for predicate in (*part.guards.values(), part.writable):
                if predicate is not None and parameters(predicate, with_state=True):
                    raise DeclarationError(f"{key} guards accept only state")
            for local, public in exports.items():
                if not isinstance(public, str) or not public.strip():
                    raise DeclarationError(f"invalid export for {key}.{local}")
                functions.append(_bind_action(key, public, model.actions[local], part))
            instruction = part.instructions
            if instruction is None and part.exports is None:
                instruction = model.instructions
            if instruction:
                guidance.append(f"[{key}] {instruction}")

        @wraps(module.initial_state)
        def initialize(**params):
            state = plain(module.initial_state(**params))
            if not isinstance(state, dict):
                raise DeclarationError("a composition must initialize an object")
            for key, model in models.items():
                args = parse(model.inputs, state.get(key, {}))
                state[key] = plain(model.initial_state(**args))
            return state

        def validate(state):
            for key, model in models.items():
                if not isinstance(state, dict) or key not in state:
                    raise InvalidState(f"missing part: {key}")
                model.check(state[key])
            if hasattr(module, "validate"):
                return query(module.validate, state)

        def summary(state):
            result = {}
            for key, model in models.items():
                local = state[key]
                result[key] = query(model.context, local) if model.context else local
            return {"parts": result, "available_actions": list(definition.available(state))}

        extra = module.actions if hasattr(module, "actions") else collect(module)
        instructions = getattr(module, "instructions", "")
        if guidance:
            instructions += "\n各部分的动作以实际可用名称为准，默认使用 部分名.动作名。\n" + "\n".join(guidance)
        definition = Architecture.load(SimpleNamespace(
            name=module.name, version=module.version, description=module.description,
            instructions=instructions.strip(), initial_state=initialize, actions=(*functions, *extra),
            context=getattr(module, "context", summary), validate=validate,
        ))
        self._exports = {fn.__name__: definition.actions[fn.__name__] for fn in functions}
        return definition
