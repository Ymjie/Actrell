"""Version-pinned Python extensions. Only data_dir survives a module reload."""

import inspect
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..kernel.errors import DeclarationError, InvalidState, KernelError
from ..kernel.values import plain


@dataclass(frozen=True)
class Context:
    instance_id: str
    data_dir: Path
    inputs: dict
    definition: dict
    state: dict
    records: dict
    revision: int
    mode: str
    phase: str | None = None
    request_id: str | None = None
    action: str | None = None
    values: dict = field(default_factory=dict)
    ref: str | None = None
    since: int | None = None
    offset: int = 0
    limit: int = 20

    @property
    def is_delivery(self):
        return self.action == "finish"


class Extension:
    def __init__(self, module=None):
        self.methods = {}
        for name in ("initialize", "observe", "act", "evaluate", "maintenance"):
            method = getattr(module, name, None)
            if method is None:
                continue
            if (not inspect.isfunction(method) or inspect.iscoroutinefunction(method)
                    or inspect.isgeneratorfunction(method) or inspect.isasyncgenfunction(method)
                    or len(inspect.signature(method).parameters) != 1):
                raise DeclarationError(f"expected synchronous {name}(ctx)")
            self.methods[name] = method
        if module and not self.methods:
            raise DeclarationError("architecture must export initialize, observe, act or evaluate")

    def call(self, name, ctx):
        default = [] if name == "evaluate" else {}
        if name not in self.methods:
            return default
        try:
            result = self.methods[name](ctx)
            if result is None:
                return default
            result = plain(result)
            if not isinstance(result, type(default)):
                raise TypeError(f"expected {type(default).__name__}")
            if name == "evaluate" and not all(isinstance(item, str) for item in result):
                raise TypeError("expected a list of gaps")
            return result
        except KernelError:
            raise
        except Exception as error:
            raise InvalidState(f"{name} failed: {error}", code="architecture.error") from error


def check_syntax(files):
    """Compile source in memory without loading a module or invoking any hooks."""
    for path, source in files.items():
        try:
            compile(source, path, "exec", dont_inherit=True)
        except SyntaxError as error:
            raise DeclarationError(f"invalid architecture: {error}") from error


@contextmanager
def load(files):
    if not files:
        yield Extension()
        return
    check_syntax(files)
    name = "_actrell_" + uuid4().hex
    with TemporaryDirectory() as tmp:
        try:
            for path, source in files.items():
                target = Path(tmp, path).resolve()
                if not target.is_relative_to(Path(tmp).resolve()) or target.suffix != ".py":
                    raise DeclarationError("invalid architecture path")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source, encoding="utf-8")
            entry = "architecture.py" if "architecture.py" in files else "architecture/__init__.py"
            spec = spec_from_file_location(name, Path(tmp, entry))
            module = module_from_spec(spec)
            sys.modules[name] = module
            try:
                spec.loader.exec_module(module)
                extension = Extension(module)
            except Exception as error:
                raise DeclarationError(f"cannot load architecture: {error}") from error
            yield extension
        finally:
            for key in tuple(sys.modules):
                if key == name or key.startswith(name + "."):
                    sys.modules.pop(key, None)
