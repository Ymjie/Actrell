"""Load trusted author code from an instance's immutable source bundle."""

import inspect
import sys
from collections.abc import Mapping
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from uuid import uuid4

from .errors import ConstraintViolation, DeclarationError, InvalidState

HOOKS = ("validate_definition", "validate_activation", "validate_role", "validate_proposal",
         "validate_delivery", "validate_change", "validate_obligation", "validate_work_type", "validate_claim", "validate_submission", "validate_advance", "check_completion", "validate_state")


class Record(Mapping):
    __slots__ = ("_fields",)

    def __init__(self, data):
        object.__setattr__(self, "_fields", MappingProxyType({k: freeze(v) for k, v in data.items()}))

    def __setattr__(self, key, value):
        raise TypeError("read-only constraint context")

    def __getitem__(self, key):
        return self._fields[key]

    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as error:
            raise AttributeError(key) from error

    def __iter__(self):
        return iter(self._fields)

    def __len__(self):
        return len(self._fields)


def freeze(value):
    if isinstance(value, dict):
        return Record(value)
    if isinstance(value, list):
        return tuple(map(freeze, value))
    return value


class Constraints:
    def __init__(self, module=None):
        self.callbacks = {}
        for name in HOOKS:
            if not hasattr(module, name):
                continue
            function = getattr(module, name)
            if (not inspect.isfunction(function) or inspect.iscoroutinefunction(function)
                    or inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function)
                    or len(inspect.signature(function).parameters) != 1):
                raise DeclarationError(f"{name} must be a synchronous function of ctx")
            inspect.signature(function).bind(None)
            self.callbacks[name] = function
        for name in dir(module):
            if name.startswith("validate_") and name not in HOOKS:
                raise DeclarationError(f"unknown constraint callback: {name}")

    def call(self, name, document, *, work=None, submission=None, participant=None, before=None, role=None,
             change=None, business_before=None, work_type=None, obligation=None):
        if name not in self.callbacks:
            return []
        data = {k: document.get(k, {}) for k in (
            "definition", "inputs", "roles", "works", "results", "work_types", "decisions", "obligations", "resources")}
        state = document.get("state", {})
        business = {k: v["value"] for k, v in document.get("business", {}).items()}
        ctx = Record(dict(data, change=change, obligation=obligation, work_type=work_type, delivery=document.get("delivery"), proposed_business=business,
                          business=business if business_before is None else business_before, state=state if before is None else before, proposed_state=state,
                          work=work, submission=submission, participant=participant, role=role))
        try:
            result = self.callbacks[name](ctx)
        except ConstraintViolation:
            raise
        except Exception as error:
            raise InvalidState(f"{name} failed: {type(error).__name__}: {error}") from error
        if name == "check_completion":
            if isinstance(result, (tuple, list)) and all(isinstance(s, str) and s.strip() for s in result):
                return list(result)
            raise InvalidState("check_completion must return a list of gap strings")
        if result is not None:
            raise InvalidState(f"{name} must return None or raise ConstraintViolation")
        return []


@contextmanager
def constraints(files):
    if not files:
        yield Constraints()
        return
    # A fresh package per operation isolates module globals and lazy relative imports.
    name = "_actrell_" + uuid4().hex
    with TemporaryDirectory() as tmp:
        try:
            for path, source in files.items():
                target = Path(tmp, path).resolve()
                if not target.is_relative_to(Path(tmp).resolve()) or target.suffix != ".py":
                    raise DeclarationError(f"invalid constraint path: {path}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source, encoding="utf-8")
                compile(source, path, "exec")
            entry = "constraints.py" if "constraints.py" in files else "constraints/__init__.py"
            spec = spec_from_file_location(name, Path(tmp, entry))
            module = module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            hooks = Constraints(module)
        except Exception as error:
            unload(name)
            raise DeclarationError(f"cannot load constraints: {error}") from error
        try:
            yield hooks
        finally:
            unload(name)


def unload(name):
    for key in tuple(sys.modules):
        if key == name or key.startswith(name + "."):
            sys.modules.pop(key, None)
