"""Discover Python architectures and open their instances in one project."""

from functools import cached_property
from pathlib import Path

from .architectures.registry import BUILTINS
from .kernel.architecture import Architecture
from .kernel.contracts import parse
from .kernel.errors import DeclarationError, InvalidRequest, InvalidState
from .kernel.instance import Instance
from .kernel.storage import Storage, check_id, check_snapshot, new_snapshot
from .kernel.values import plain


class Runtime:
    def __init__(self, project_root, *, storage: Storage | None = None):
        self.root = Path(project_root).expanduser().resolve()
        self._injected = storage
        self._models = {}
        for module in BUILTINS:
            self.register(module)

    @cached_property
    def _storage(self) -> Storage:
        if self._injected is not None:
            return self._injected
        from .storage.file import FileStorage
        return FileStorage(self.root / ".trellis" / "instances")

    def register(self, module):
        """Register one trusted, imported Python module in this runtime."""
        model = Architecture.load(module)
        if model.name in self._models:
            raise DeclarationError(f"duplicate architecture: {model.name}")
        self._models[model.name] = model

    def _model(self, name):
        if not isinstance(name, str) or name not in self._models:
            raise InvalidRequest(f"unknown architecture: {name}")
        return self._models[name]

    def architectures(self):
        return [{**model.identity, "description": model.description} for model in self._models.values()]

    def describe(self, name):
        return self._model(name).describe()

    def activate(self, name, params=None):
        model = self._model(name)
        args = parse(model.inputs, params)
        state = plain(model.initial_state(**args))
        model.check(state)
        snapshot = new_snapshot(model.identity, state)
        self._storage.create(snapshot)
        return Instance(self._storage, snapshot["id"], model)

    def instances(self):
        return self._storage.instances()

    def open(self, instance_id):
        check_id(instance_id)
        document = self._storage.read(instance_id)
        check_snapshot(document, instance_id)
        binding = document["architecture"]
        model = self._model(binding["name"])
        if model.version != binding["version"]:
            raise InvalidState(
                f"{model.name}: instance requires version {binding['version']}, registered {model.version}"
            )
        model.check(document["state"])
        return Instance(self._storage, instance_id, model)
