"""Version-pinned Python extensions. Only data_dir survives a module reload."""

import inspect
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..kernel.errors import DeclarationError, InvalidRequest, InvalidState, KernelError
from ..kernel.values import plain

HOOKS = ("initialize", "observe", "act", "evaluate", "maintenance", "tasks")


@dataclass(frozen=True)
class Reference:
    key: str
    name: str
    short: str
    version: int
    revision: int
    summary: str = ""

    @property
    def token(self):
        return f"{self.short}@{self.version}"

    def describe(self):
        return {"name": self.name, "ref": self.short, "summary": self.summary}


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
    observed_revision: int | None = None
    delivery: dict | None = None
    actor: dict | None = None
    task: dict | None = None
    tasks: dict = field(default_factory=dict)

    def resolve(self, value, candidates, *, field):
        """Resolve only within the architecture's eligible objects, under the write lock."""
        prefix, _, version = value.rpartition("@")
        short = prefix if version.isdecimal() else value
        named, by_short = [], []
        for item in candidates:
            if short == item.short:
                by_short.append(item)
            elif value == item.name:
                named.append(item)
        matches = by_short or named
        if not matches:
            raise InvalidRequest("找不到对应的业务对象", field=field, code="reference.unknown")
        if len(matches) > 1:
            raise InvalidRequest("引用不唯一", field=field, code="reference.ambiguous",
                                 candidates=[item.describe() for item in matches])
        item = matches[0]
        pinned = by_short and value != item.short
        observed = self.action is None or (self.observed_revision is not None and item.revision <= self.observed_revision)
        if (pinned and value != item.token) or (not pinned and not observed and item.revision != self.revision + 1):
            raise InvalidRequest("引用已变化，请核对当前内容", field=field, code="reference.stale",
                                 current=item.describe(), category="revision_conflict")
        return item

    @property
    def is_delivery(self):
        return self.action == "finish"


class Extension:
    def __init__(self, module=None, *, tasks=False):
        self.methods = {}
        for name in HOOKS:
            if name == "tasks" and not tasks:
                continue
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
        except KernelError as error:
            error.violation["owner"] = "architecture"
            raise
        except Exception as error:
            raise InvalidState(f"{name} failed: {error}", code="architecture.error", owner="architecture") from error


def check_syntax(files):
    """Compile source in memory without loading a module or invoking any hooks."""
    for path, source in files.items():
        try:
            compile(source, path, "exec", dont_inherit=True)
        except SyntaxError as error:
            raise DeclarationError(f"invalid architecture: {error}") from error


@contextmanager
def load(files, *, tasks=False):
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
                extension = Extension(module, tasks=tasks)
            except Exception as error:
                raise DeclarationError(f"cannot load architecture: {error}") from error
            yield extension
        finally:
            for key in tuple(sys.modules):
                if key == name or key.startswith(name + "."):
                    sys.modules.pop(key, None)
