"""Read-only architecture discovery and per-source definition selection."""

from .schema import EXTRACTION, flow_diagnostics
from .definitions import Definitions, build
from ..kernel.errors import InvalidRequest
from ..kernel.storage import runtime_version
from ..kernel.values import plain
from .libraries import Libraries
from .trust import Trust


class Catalog(Libraries):
    def __init__(self, project=None):
        super().__init__(project)
        self.trust = Trust(self.home)

    def store(self, name):
        return Definitions(self.home, self.resolve(name))

    def describe(self, name, ref=None):
        name = self.qualify(name)
        if self.project and name.startswith("project/"):
            if ref == "original":
                return {"original": self.project.load(name)["bundle"]["original"]}
            if ref is not None:
                raise InvalidRequest("项目架构可直接查看 definition", field="ref", code="architecture.ref")
            return self.project.describe(name)
        store = self.store(name)
        source = store.source
        if ref == "original":
            return {**source.metadata(), "original": source.bundle["original"]}
        if ref == "extraction":
            return plain(EXTRACTION)
        if ref is not None:
            raise InvalidRequest("unknown architecture reference", field="ref", code="architecture.ref")
        summary = store.summary(with_definition=True)
        return {**source.metadata(), "contract_version": runtime_version(summary["definition"] or {}), "path": str(source.directory),
                "original": source.bundle["original"], "trust_status": self.trust.status(source),
                "code": sorted(source.bundle["files"]), "requirements": source.bundle["requirements"], "definition": summary["definition"],
                "definition_revision": summary["revision"], "definition_id": summary["selected"],
                "definition_source": summary["definition_source"], "candidates": summary["candidates"],
                "diagnostics": summary["diagnostics"] + flow_diagnostics(summary["definition"]),
                "guides": list(source.bundle["guides"])}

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
                return None
        return {"architecture": {"name": source.qualified_name, "version": source.version},
                "bundle": source.bundle, "definition_revision": len(history),
                "definition_id": item["definition_id"], "definition": item["definition"]}
