"""Discover Python architectures and open their instances in one project."""

from pathlib import Path

from .architectures.registry import BUILTINS
from .kernel.architecture import Architecture
from .kernel.contracts import parse
from .kernel.errors import DeclarationError, InvalidRequest, InvalidState
from .kernel.instance import Instance
from .kernel.storage import Storage, check_id, check_snapshot, new_snapshot
from .kernel.values import plain
from .project import load_config
from .storage.registry import select_backend


class Runtime:
    def __init__(self, project_root, *, config=None, storage: Storage | None = None):
        self.root = Path(project_root).expanduser().resolve()
        self._config = load_config(self.root, config)
        self._injected = storage
        self._models = {}
        for module in BUILTINS:
            self.register(module)

    @property
    def _storage(self) -> Storage:
        if self._injected is not None:
            return self._injected
        return select_backend(self.root, self._config["storage"])[1]

    @property
    def config(self):
        settings = plain(self._config)
        storage = settings["storage"]
        if self._injected is not None:
            storage["resolved_backend"] = "injected"
        else:
            try:
                storage["resolved_backend"], _ = select_backend(self.root, storage)
            except InvalidState as error:
                storage.update(resolved_backend=None, error=str(error))
        return settings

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
        storage = self._storage
        storage.create(snapshot)
        return Instance(storage, snapshot["id"], model)

    def instances(self):
        return self._storage.instances()

    def open(self, instance_id):
        check_id(instance_id)
        storage = self._storage
        document = storage.read(instance_id)
        check_snapshot(document, instance_id)
        binding = document["architecture"]
        model = self._model(binding["name"])
        if model.version != binding["version"]:
            raise InvalidState(
                f"{model.name}: instance requires version {binding['version']}, registered {model.version}"
            )
        model.check(document["state"])
        return Instance(storage, instance_id, model)
