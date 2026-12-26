"""Project boundary for architecture discovery and immutable instance bindings."""

from pathlib import Path

from .catalog import Catalog
from .definitions import build, record
from .kernel.contracts import parse, retained_fields
from .kernel.errors import InvalidRequest
from .instance import Instance
from .kernel.facts import enabled
from .interaction import Presenter, public
from .kernel.storage import check_id, new_snapshot
from .kernel.payload import check_payload
from .kernel.values import plain
from .kernel.work import Flow, initialize
from .project import load_config
from .storage.registry import select_backend
from .trials import Trial, list_trials


class Runtime:
    def __init__(self, root=".", *, config=None, storage=None, _presenter=None):
        self.root = Path(root).resolve()
        self._presenter = _presenter or Presenter()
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
            return self._presenter.render("libraries", self.catalog.listing(self.catalog.trust))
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
        try:
            source = self.catalog.resolve(name)
        except InvalidRequest as error:
            if error.code == "architecture.missing" and self._snapshot_exists(name, version):
                return trust.update(name, version)
            raise
        if not revoke and source.version != version:
            if self._snapshot_exists(source.qualified_name, version):
                return trust.update(source.qualified_name, version)
            raise InvalidRequest("architecture version mismatch", field="version",
                                 category="revision_conflict", current=source.version)
        return trust.update(source.qualified_name, version, revoke)

    def _snapshot_exists(self, name, version):
        identity = {"name": name, "version": version}
        return (any(row["architecture"] == identity for row in self.instances()) or
                any(row["architecture"] == identity for row in self.trials()))

    @public
    def definitions(self, name, *, ref=None, select=None, expected_revision=None,
                    diff=None, export=None, output=None, overwrite=None):
        store = self.catalog.store(name)
        history = store.selections()
        if sum(arg is not None for arg in (ref, select, diff, export)) > 1:
            raise InvalidRequest("conflicting definition operations")
        if expected_revision is not None and select is None:
            raise InvalidRequest("expected selection", field="expected_revision")
        if export is None and (output is not None or overwrite is not None):
            raise InvalidRequest("expected export", field="output")
        if diff is not None:
            if not isinstance(diff, (list, tuple)) or len(diff) != 2:
                raise InvalidRequest("expected two IDs", field="diff")
            result = store.compare(*diff)
        elif export is not None:
            result = store.export(export, output, overwrite)
        elif select is not None:
            item = store.get(select)
            source = store.source
            binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
            with self.catalog.trust.hooks(binding) as hooks:
                hooks.call("validate_definition", {"definition": item["definition"]})
                if "provenance" not in item:
                    store.save(item, self._record(source, "package", None, hooks))
            expected = len(history) if expected_revision is None else expected_revision
            result = store.select(select, expected)
        elif ref is not None:
            item = store.get(ref)
            result = {**item, "records": store.history(ref) if "provenance" in item else []}
        else:
            result = store.summary()
        return self._presenter.render("definitions", {**store.source.metadata(), **result})

    @public
    def compile(self, name, *, definition=None, version=None, model=None, check=False):
        if definition is None:
            if check or version is not None or model is not None:
                raise InvalidRequest("missing definition", field="definition", code="activation.definition")
            return self._presenter.render("compile", self.catalog.describe(name))
        store = self.catalog.store(name)
        source = store.source
        check_payload(model, "model")
        artifact = build(source, definition, version)
        binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
        with self.catalog.trust.hooks(binding) as hooks:
            hooks.call("validate_definition", {"definition": artifact["definition"]})
            event = self._record(source, "compile", model, hooks)
        result = {"accepted": True, "check": check, **source.metadata(), **artifact, **event}
        if not check:
            result["created"] = store.save(artifact, event)
        return self._presenter.render("compile", result)

    def _record(self, source, origin, model, hooks):
        guide = self._presenter.guide
        return record(source, origin, model, guide.version if guide else None, hooks.callbacks)

    @public
    def activate(self, name, inputs=None, *, definition=None, version=None, check=False,
                 definition_id=None, model=None, trial=False):
        store = self.catalog.store(name)
        check_payload(model, "model")
        check_payload(inputs, "inputs")
        binding = self.catalog.prepare(store, definition, version, definition_id)
        effective = binding["definition"]
        with self.catalog.trust.hooks(binding) as hooks:
            hooks.call("validate_definition", {"definition": effective})
            fields = effective["inputs"]
            try:
                if isinstance(inputs, dict):
                    for key in inputs:
                        if key not in fields:
                            raise InvalidRequest("unknown input", field=key, code="activation.inputs")
                params = parse(fields, inputs, resolve=lambda _: False)
            except InvalidRequest as error:
                error.violation["parameters"].update(inputs=fields, definition_id=definition_id,
                    retained=retained_fields(fields, inputs, error, lambda _: False))
                raise
            check_payload(params, "inputs")
            document = new_snapshot(binding, params)
            initialize(document, hooks)
            if check:
                flow = Flow(document, hooks)
                preview = {"accepted": True, "check": True, "definition_id": binding["definition_id"], "inputs": params,
                           "capabilities": enabled(flow), "constraints": list(hooks.callbacks),
                           "gaps": flow.gaps()}
                preview["completion"] = effective["completion"]
        if check:
            return self._presenter.render("activate", preview)
        if definition is not None and not trial:
            event = self._record(store.source, "activate", model, hooks)
            artifact = {"definition": effective, "definition_id": binding["definition_id"],
                        "contract_version": document["contract_version"], "architecture_version": store.source.version}
            store.save(artifact, event)
            # An explicit inline definition must not displace an author's featured version.
            packaged, _ = store.inspect_package()
            if not packaged or document["definition_revision"]:
                selection = store.select(binding["definition_id"], 0, first=True)
                document["definition_revision"] = selection["revision"]
        identity = document["architecture"]
        if identity["name"].startswith("builtin/") and document["bundle"]["files"]:
            # Keep the installed digest available if a later upgrade removes this builtin.
            self.catalog.trust.update(identity["name"], identity["version"])
        if trial:
            document["id"] = "t-" + document["id"][2:]
            storage = Trial(self.catalog.home, document["id"])
            storage.create(document, self.config["storage"]["backend"])
        else:
            storage = self._storage
            storage.create(document)
        return Instance(storage, document["id"], presenter=self._presenter, trust=self.catalog.trust)

    @public
    def trials(self, *, remove=None):
        if remove is not None:
            return Trial(self.catalog.home, remove).remove()
        return list_trials(self.catalog.home)

    @public
    def instances(self):
        return plain(self._storage.instances())

    @public
    def open(self, instance_id):
        check_id(instance_id)
        storage = Trial(self.catalog.home, instance_id) if instance_id.startswith("t-") else self._storage
        instance = Instance(storage, instance_id, presenter=self._presenter, trust=self.catalog.trust)
        instance._read()
        return instance
