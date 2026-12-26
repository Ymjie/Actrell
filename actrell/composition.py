"""Bind ordinary architecture definitions to isolated sections of one state draft."""

import inspect
from dataclasses import dataclass, field
from functools import wraps
from importlib import import_module
from pkgutil import iter_modules
from types import SimpleNamespace
from typing import Callable

from .kernel.architecture import Architecture, startup_fields
from .kernel.contracts import parameters, parse, template
from .kernel.errors import DeclarationError, InvalidRequest, InvalidState
from .kernel.interfaces import action, collect, query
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
            if hasattr(part.module, "state_contract") and not hasattr(part.module, "initial_state"):
                raise DeclarationError(f"{key} is an atom: call its Python functions directly in the architecture")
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
            return {"parts": result}

        extra = module.actions if hasattr(module, "actions") else collect(module)
        instructions = getattr(module, "instructions", "")
        if guidance:
            instructions += "\n按父级工作提供的表单操作。\n" + "\n".join(guidance)
        definition = Architecture.load(SimpleNamespace(
            name=module.name, version=module.version, description=module.description,
            instructions=instructions.strip(), initial_state=initialize, actions=(*functions, *extra),
            context=getattr(module, "context", summary), validate=validate,
            **{name: getattr(module, name) for name in ("input_fields", "advance", "proposals", "prepare",
                                                       "receive", "rejected", "completion", "references", "work_current", "visible")
               if hasattr(module, name)},
        ))
        self._exports = {fn.__name__: definition.actions[fn.__name__] for fn in functions}
        return definition


def _reference(module):
    path = getattr(module, "__name__", None)
    if path and path.startswith("_actrell_project_"):
        path = path.partition(".")[2]
    return {"module": path, "name": module.name, "version": module.version}


def _definition(module):
    view = _reference(module)
    dependencies = getattr(module, "used_atoms", None)
    if dependencies is None:
        dependencies = [obj for obj in vars(module).values()
                        if inspect.ismodule(obj) and obj.__package__ == f"{__package__}.atoms"
                        and hasattr(obj, "state_contract")]
    if dependencies:
        view["atoms"] = [_reference(atom) for atom in dependencies]
    if hasattr(module, "composition"):
        parts = {}
        for key, part in module.composition.parts.items():
            child = _definition(part.module)
            if part.exports is not None:
                child["exports"] = dict(part.exports)
            if part.guards:
                child["guarded_actions"] = list(part.guards)
            if part.writable is not None:
                child["write_guard"] = True
            parts[key] = child
        view["parts"] = parts
    if hasattr(module, "authoring"):
        view["authoring"] = module.authoring
    return view


def developer_view(module, model):
    """Describe the source definition, including original inputs before project defaults."""
    view = model.describe()
    fields = startup_fields(module)
    view.update(_definition(module), inputs=fields, template=template(fields))
    view["actions"] = {name: plain(spec.metadata) for name, spec in model.actions.items()}
    return view


def atoms(name=None):
    """Discover public modules from the optional atom library, independently of project code."""
    package = f"{__package__}.atoms"
    try:
        library = import_module(package)
    except ModuleNotFoundError as error:
        if error.name != package:
            raise
        paths = []
    else:
        paths = sorted(item.name for item in iter_modules(library.__path__) if not item.name.startswith("_"))
    if name is None:
        modules = (import_module(f"{package}.{path}") for path in paths)
        return [{"name": item.name, "version": item.version, "description": item.description}
                for item in modules if hasattr(item, "state_contract")]
    if name not in paths:
        raise InvalidRequest(f"unknown atom: {name}")
    module = import_module(f"{package}.{name}")
    if not hasattr(module, "state_contract"):
        raise InvalidRequest(f"unknown atom: {name}")
    methods = {
        key: {"signature": str(inspect.signature(fn)), "description": inspect.getdoc(fn)}
        for key, fn in vars(module).items()
        if not key.startswith("_") and inspect.isfunction(fn) and fn.__module__ == module.__name__
    }
    return {
        **_reference(module), "description": module.description, "state": module.state_contract,
        "methods": methods, "guarantees": module.guarantees, "examples": plain(module.examples),
    }
