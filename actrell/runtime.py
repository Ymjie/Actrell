"""Discover Python architectures and open their instances in one project."""

from functools import cached_property
from importlib import import_module
from pathlib import Path

from .kernel.architecture import Architecture
from .kernel.contracts import parse, validate
from .kernel.errors import DeclarationError, InvalidRequest, InvalidState
from .kernel.instance import Instance
from .kernel.storage import Storage, check_id, check_snapshot, new_snapshot
from .kernel.values import plain
from .project import builtin_modules, load_config
from .project_modules import project_module
from .storage.registry import select_backend


class Runtime:
    def __init__(self, project_root, *, config=None, storage: Storage | None = None):
        self.root = Path(project_root).expanduser().resolve()
        self._config = load_config(self.root, config)
        self._injected = storage
        architectures = self._config["architectures"]
        self._builtins = {}
        self._sources = {}
        for name in architectures["builtins"]:
            path = builtin_modules()[name]
            try:
                module = import_module(f".architectures.{path}", __package__)
            except ImportError as error:
                raise DeclarationError(f"cannot import built-in {name}: {error}") from error
            self._register(self._builtins, module)

    @cached_property
    def _models(self):
        # Config and instance listing also work when a project module cannot load.
        models = self._builtins.copy()
        for name in self._config["architectures"]["modules"]:
            self._register(models, project_module(self.root, name))
        return models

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
        """Register one imported Python module in this runtime."""
        self._register(self._models, module)

    def _register(self, models, module):
        if hasattr(module, "composition"):
            from .composition import load
            model = load(module)
        else:
            model = Architecture.load(module)
        if model.name in models:
            raise DeclarationError(f"duplicate architecture: {model.name}")
        defaults = self._config["architectures"]["defaults"].get(model.name, {})
        for key, value in defaults.items():
            field = f"architectures.defaults.{model.name}.{key}"
            if key not in model.inputs:
                raise InvalidRequest("unknown parameter", field=field)
            spec = model.inputs[key]
            validate(value, spec, field)
            spec.update(required=False, default=value)
        models[model.name] = model
        self._sources[model.name] = module

    def _model(self, name):
        if not isinstance(name, str) or name not in self._models:
            raise InvalidRequest(f"unknown architecture: {name}")
        return self._models[name]

    def architectures(self):
        return [{**model.identity, "description": model.description} for model in self._models.values()]

    def describe(self, name, *, development=False):
        model = self._model(name)
        if development:
            from .composition import developer_view
            return developer_view(self._sources[name], model)
        return model.describe()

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
