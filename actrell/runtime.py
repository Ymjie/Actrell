"""Project boundary for architecture discovery and immutable instance bindings."""

from pathlib import Path

from .catalog import Catalog
from .kernel.constraints import constraints
from .kernel.contracts import parse
from .kernel.errors import InvalidRequest
from .kernel.instance import Instance
from .kernel.facts import enabled
from .kernel.protocol import summary
from .kernel.storage import check_id, new_snapshot
from .kernel.values import plain
from .kernel.work import Flow, initialize
from .project import load_config
from .storage.registry import select_backend


class Runtime:
    def __init__(self, root=".", *, config=None, storage=None):
        self.root = Path(root).resolve()
        self.catalog = Catalog(self.root)
        self.config = load_config(self.root, config)
        if storage is None:
            backend, storage = select_backend(self.root, self.config["storage"])
            self.config["storage"]["backend"] = backend
        self._storage = storage

    def architectures(self, name=None, *, ref=None):
        if name is None:
            return sorted(self.catalog.entries())
        return self.catalog.describe(name, ref)

    def activate(self, name, inputs=None, *, definition=None, version=None, check=False, replace=None):
        binding = self.catalog.prepare(name, definition, version, replace)
        effective = binding["definition"]
        with constraints(binding["bundle"]["files"]) as hooks:
            hooks.call("validate_definition", {"definition": effective})
            if isinstance(inputs, dict):
                for key in inputs:
                    if key not in effective["inputs"]:
                        raise InvalidRequest("定义放入 --definition，位置参数只填 inputs 的值。当前输入字段为 "
                                             + str(list(effective["inputs"])), field=key)
            params = parse(effective["inputs"], inputs, resolve=lambda _: False)
            document = new_snapshot(binding, params)
            initialize(document, hooks)
            if check:
                audit = {"definition": effective, "capabilities": enabled(Flow(document, hooks)),
                         "delivery_mode": "fixed" if effective["completion"].get("final") else "open",
                         "inputs": effective["inputs"], "completion": effective["completion"],
                         "parallel": effective.get("parallel"), "kinds": effective["kinds"],
                         "constraints": list(hooks.callbacks)}
                return {"check": True, "audit": audit, **summary(Flow(document, hooks))}
        if definition is not None:
            self.catalog.publish(binding["architecture"]["version"], effective, binding["definition_revision"])
        self._storage.create(document)
        return Instance(self._storage, document["id"])

    def instances(self):
        return plain(self._storage.instances())

    def open(self, instance_id):
        check_id(instance_id)
        instance = Instance(self._storage, instance_id)
        instance._read()
        return instance
