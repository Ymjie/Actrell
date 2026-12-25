"""Discover Python architectures and open their instances in one project."""

from pathlib import Path

from .architectures.registry import BUILTINS
from .kernel.architecture import Architecture
from .kernel.contracts import parse
from .kernel.errors import DeclarationError, InvalidRequest, InvalidState
from .kernel.instance import Instance
from .kernel.storage import INSTANCE_ID, Store, header
from .kernel.values import plain


class Runtime:
    def __init__(self, project_root):
        self.root = Path(project_root).expanduser().resolve()
        self._directory = self.root / ".trellis" / "instances"
        self._models = {}
        for module in BUILTINS:
            self.register(module)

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
        return Instance(Store.create(self._directory, model.identity, state), model)

    def instances(self):
        return [
            header(Store(self._directory, path.name).read())
            for path in sorted(self._directory.glob("i-*"))
            if INSTANCE_ID.fullmatch(path.name) and (path / "instance.json").is_file()
        ]

    def open(self, instance_id):
        store = Store(self._directory, instance_id)
        document = store.read()
        binding = document["architecture"]
        model = self._model(binding["name"])
        if model.version != binding["version"]:
            raise InvalidState(
                f"{model.name}: instance requires version {binding['version']}, registered {model.version}"
            )
        model.check(document["state"])
        return Instance(store, model)
