"""Architecture discovery and per-source definition selection."""

from .schema import EXTRACTION, flow_diagnostics
from .definitions import Definitions
from ..kernel.errors import InvalidRequest
from ..interaction.advice import load_guidance
from ..kernel.storage import CONTRACT_VERSION
from ..kernel.values import plain
from .libraries import Libraries
from .trust import Trust


class Catalog(Libraries):
    def __init__(self, project=None):
        super().__init__(project)
        self.trust = Trust(self.home)

    def store(self, name):
        return Definitions(self.home, self.resolve(name))

    def guidance_directory(self, name):
        if name.startswith("project/"):
            method = self.project.path(name)
            return method.parent.parent / "guidance" / method.stem
        return self.locate(name)[1] / "guidance"

    def guidance(self, name, key):
        return load_guidance(self.guidance_directory(name), key)

    def describe(self, name, ref=None):
        name = self.qualify(name)
        if self.project and name.startswith("project/"):
            if ref == "original":
                return {"original": self.project.load(name)["bundle"]["original"]}
            if ref is not None:
                raise InvalidRequest("项目架构可直接查看 definition", field="ref", code="architecture.ref")
            binding = self.project.load(name)
            self.project.archive(binding)
            return self.project.describe(name, item=binding)
        store = self.store(name)
        source = store.source
        if ref == "original":
            return {**source.metadata(), "original": source.bundle["original"]}
        if ref == "extraction":
            return plain(EXTRACTION)
        if ref is not None:
            raise InvalidRequest("unknown architecture reference", field="ref", code="architecture.ref")
        summary = store.summary(with_definition=True)
        return {**source.metadata(), "contract_version": CONTRACT_VERSION, "path": str(source.directory),
                "original": source.bundle["original"], "trust_status": self.trust.status(source),
                "code": sorted(source.bundle["files"]), "requirements": source.bundle["requirements"], "definition": summary["definition"],
                "definition_revision": summary["revision"], "definition_id": summary["selected"],
                "definition_source": summary["definition_source"], "candidates": summary["candidates"],
                "diagnostics": summary["diagnostics"] + flow_diagnostics(summary["definition"]),
                "guides": list(source.bundle["guides"])}

    def binding(self, name, version=None):
        name = self.qualify(name)
        if name.startswith("project/"):
            return self.project.snapshot(name, version) if version is not None else self.project.load(name)
        item = self.prepare(self.store(name), version, None)
        if item is None:
            raise InvalidRequest("请选择已核对的架构包候选", code="definition.review_required", ref=name)
        return item

    def prepare(self, store, version, key):
        source = store.source
        if version is not None and version != source.version:
            raise InvalidRequest("architecture version mismatch", field="version", category="revision_conflict",
                                 current=source.version)
        history = store.selections()
        selected = history[-1]["definition_id"] if history else None
        if key is not None:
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
