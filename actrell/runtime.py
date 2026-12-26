"""Project boundary for architecture discovery and immutable instance bindings."""

from pathlib import Path

from .catalog import Catalog
from .kernel.constraints import constraints
from .kernel.contracts import parse
from .kernel.errors import InvalidRequest
from .instance import Instance
from .kernel.facts import enabled, facts
from .interaction import Presenter, public
from .kernel.storage import check_id, new_snapshot
from .kernel.values import plain
from .kernel.work import Flow, initialize
from .project import load_config
from .storage.registry import select_backend


class Runtime:
    def __init__(self, root=".", *, config=None, storage=None):
        self.root = Path(root).resolve()
        self._presenter = Presenter()
        self.catalog = Catalog(self.root)
        self.config = load_config(self.root, config)
        if storage is None:
            backend, storage = select_backend(self.root, self.config["storage"])
            self.config["storage"]["backend"] = backend
        self._storage = storage

    def configuration(self):
        _, diagnostics = self.catalog.scan()
        return {**plain(self.config), "home": str(self.catalog.home), "project": str(self.root),
                "libraries": {name: str(path) for name, path in self.catalog.roots.items()},
                "diagnostics": diagnostics}

    @public
    def architectures(self, name=None, *, ref=None):
        if name is None:
            return self.catalog.listing()
        return self._presenter.render("architectures", self.catalog.describe(name, ref), ref=ref)

    @public
    def activate(self, name, inputs=None, *, definition=None, version=None, check=False, replace=None):
        binding = self.catalog.prepare(name, definition, version, replace)
        effective = binding["definition"]
        with constraints(binding["bundle"]["files"]) as hooks:
            hooks.call("validate_definition", {"definition": effective})
            if isinstance(inputs, dict):
                for key in inputs:
                    if key not in effective["inputs"]:
                        raise InvalidRequest("unknown input", field=key, code="activation.inputs",
                                             inputs=effective["inputs"])
            params = parse(effective["inputs"], inputs, resolve=lambda _: False)
            document = new_snapshot(binding, params)
            initialize(document, hooks)
            if check:
                audit = {"definition": effective, "capabilities": enabled(Flow(document, hooks)),
                         "delivery_mode": "fixed" if effective["completion"].get("final") else "open",
                         "inputs": effective["inputs"], "completion": effective["completion"],
                         "parallel": effective.get("parallel"), "kinds": effective["kinds"],
                         "constraints": list(hooks.callbacks)}
                preview = {"check": True, "audit": audit, **facts(Flow(document, hooks))}
        if check:
            return self._presenter.render("activate", preview)
        if definition is not None:
            self.catalog.publish(binding["architecture"]["version"], effective, binding["definition_revision"])
        self._storage.create(document)
        return Instance(self._storage, document["id"], presenter=self._presenter)

    @public
    def instances(self):
        return plain(self._storage.instances())

    @public
    def open(self, instance_id):
        check_id(instance_id)
        instance = Instance(self._storage, instance_id, presenter=self._presenter)
        instance._read()
        return instance
