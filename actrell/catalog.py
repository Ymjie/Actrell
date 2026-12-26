"""Read-only architecture discovery and per-source definition selection."""

from .definitions import Definitions, build
from .kernel.definition import EXTRACTION
from .kernel.errors import InvalidRequest
from .kernel.facts import CAPABILITIES
from .kernel.storage import CONTRACT_VERSION
from .kernel.values import plain
from .libraries import Libraries
from .trust import Trust


class Catalog(Libraries):
    def __init__(self):
        super().__init__()
        self.trust = Trust(self.home)

    def store(self, name):
        return Definitions(self.home, self.resolve(name))

    def describe(self, name, ref=None):
        store = self.store(name)
        source = store.source
        if ref == "original":
            return {**source.metadata(), "original": source.bundle["original"]}
        if ref == "extraction":
            return plain(EXTRACTION)
        if ref in CAPABILITIES:
            return {"capability": ref}
        if ref is not None:
            raise InvalidRequest("unknown architecture reference", field="ref", code="architecture.ref")
        summary = store.summary(with_definition=True)
        return {**source.metadata(), "contract_version": CONTRACT_VERSION, "path": str(source.directory),
                "original": source.bundle["original"], "trust_status": self.trust.status(source),
                "constraints": sorted(source.bundle["files"]), "definition": summary["definition"],
                "definition_revision": summary["revision"], "definition_id": summary["selected"],
                "definition_source": summary["definition_source"], "candidates": summary["candidates"],
                "diagnostics": summary["diagnostics"],
                "extraction": plain(EXTRACTION), "capabilities": list(CAPABILITIES)}

    def prepare(self, store, data, version, key):
        source = store.source
        if version is not None and version != source.version:
            raise InvalidRequest("architecture version mismatch", field="version", category="revision_conflict",
                                 current=source.version)
        history = store.selections()
        selected = history[-1]["definition_id"] if history else None
        if data is not None:
            if key is not None:
                raise InvalidRequest("conflicting definition sources", field="definition_id")
            item = build(source, data, version)
        elif key is not None:
            item = store.get(key)
        elif selected:
            item = store.local(selected)
        else:
            item = store.packaged()
            if item is None:
                raise InvalidRequest("missing definition", field="definition", code="activation.definition")
        return {"architecture": {"name": source.qualified_name, "version": source.version},
                "bundle": source.bundle, "definition_revision": len(history),
                "definition_id": item["definition_id"], "definition": item["definition"]}
