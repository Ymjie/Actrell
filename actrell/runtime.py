"""Project boundary for architecture discovery and immutable instance bindings."""

from pathlib import Path

from .catalog import Catalog
from .definitions import Definitions, build, record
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
        self.catalog = Catalog()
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
            return self.catalog.listing(self.catalog.trust)
        return self._presenter.render("architectures", self.catalog.describe(name, ref), ref=ref)

    @public
    def trust(self, name=None, *, version=None, revoke=False):
        trust = self.catalog.trust
        if name is None:
            if revoke or version is not None:
                raise InvalidRequest("missing architecture", field="name")
            return {"trusted": trust.records()}
        if revoke and "/" in name:
            return trust.update(name, version, True)
        source = self.catalog.resolve(name)
        if not revoke and source.version != version:
            raise InvalidRequest("architecture version mismatch", field="version",
                                 category="revision_conflict", current=source.version)
        return trust.update(source.qualified_name, version, revoke)

    @public
    def definitions(self, name, *, ref=None, select=None, expected_revision=None):
        store = self.catalog.store(name)
        history = store.selections()
        if ref is not None and select is not None:
            raise InvalidRequest("conflicting definition operations")
        if select is not None:
            item = store.local(select)
            source = store.source
            binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
            with self.catalog.trust.hooks(binding) as hooks:
                hooks.call("validate_definition", {"definition": item["definition"]})
            expected = len(history) if expected_revision is None else expected_revision
            result = store.select(select, expected)
        elif ref is not None:
            result = {**store.local(ref), "records": store.history(ref)}
        else:
            result = {"candidates": store.candidates(), "history": history, "revision": len(history),
                      "selected": history[-1]["definition_id"] if history else None}
        return self._presenter.render("definitions", {**store.source.metadata(), **result})

    @public
    def compile(self, name, *, definition=None, version=None, model=None, check=False):
        source = self.catalog.resolve(name)
        store = Definitions(self.catalog.home, source)
        if definition is None:
            if check or version is not None or model is not None:
                raise InvalidRequest("missing definition", field="definition", code="activation.definition")
            return {**self.architectures(name), "candidates": store.candidates(),
                    "contract": self.architectures(name, ref="extraction")}
        artifact = build(source, definition, version)
        binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
        with self.catalog.trust.hooks(binding) as hooks:
            hooks.call("validate_definition", {"definition": artifact["definition"]})
            event = self._record(source, "compile", model, hooks)
        result = {"accepted": True, "check": check, **artifact, **event}
        if not check:
            result["created"] = store.save(artifact, event)
        return self._presenter.render("compile", result)

    def _record(self, source, origin, model, hooks):
        guide = self._presenter.guide
        return record(source, origin, model, guide.version if guide else None, hooks.callbacks)

    @public
    def activate(self, name, inputs=None, *, definition=None, version=None, check=False,
                 definition_id=None, model=None):
        store = self.catalog.store(name)
        binding = self.catalog.prepare(store, definition, version, definition_id)
        effective = binding["definition"]
        with self.catalog.trust.hooks(binding) as hooks:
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
            event = self._record(store.source, "activate", model, hooks)
            artifact = {"definition": effective, "definition_id": binding["definition_id"],
                        "contract_version": document["contract_version"], "architecture_version": store.source.version}
            store.save(artifact, event)
            selection = store.select(binding["definition_id"], 0, first=True)
            document["definition_revision"] = selection["revision"]
        identity = document["architecture"]
        if identity["name"].startswith("builtin/") and document["bundle"]["files"]:
            # Keep the installed digest available if a later upgrade removes this builtin.
            self.catalog.trust.update(identity["name"], identity["version"])
        self._storage.create(document)
        return Instance(self._storage, document["id"], presenter=self._presenter, trust=self.catalog.trust)

    @public
    def instances(self):
        return plain(self._storage.instances())

    @public
    def open(self, instance_id):
        check_id(instance_id)
        instance = Instance(self._storage, instance_id, presenter=self._presenter, trust=self.catalog.trust)
        instance._read()
        return instance
