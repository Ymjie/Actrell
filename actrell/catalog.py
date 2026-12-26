"""Markdown discovery, content versions and first-writer definition publication."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .kernel.constraints import constraints
from .kernel.definition import EXTRACTION, extract
from .kernel.facts import CAPABILITIES
from .libraries import Libraries
from .kernel.errors import InvalidRequest
from .kernel.storage import CONTRACT_VERSION
from .kernel.values import canonical, decode, plain


class Catalog(Libraries):
    def __init__(self, root):
        super().__init__()
        self.cache = root / ".actrell" / "definitions" / CONTRACT_VERSION

    def load(self, name):
        source = self.resolve(name)
        bundle, digest = source.bundle, source.version
        saved, revision = self.latest(digest)
        if saved is not None:
            saved = extract(bundle["original"], saved)
        return bundle, digest, saved, revision

    def latest(self, digest):
        revision = 0
        while (self.cache / f"{digest}.{revision + 1}.json").is_file():
            revision += 1
        if not revision:
            return None, 0
        return decode((self.cache / f"{digest}.{revision}.json").read_text(encoding="utf-8")), revision

    def describe(self, name, ref=None):
        bundle, digest, saved, revision = self.load(name)
        with constraints(bundle["files"]) as hooks:
            if saved is not None:
                hooks.call("validate_definition", {"definition": saved})
            if ref == "extraction":
                return plain(EXTRACTION)
            if ref in CAPABILITIES:
                return {"capability": ref}
            if ref is not None:
                raise InvalidRequest("unknown architecture reference", field="ref", code="architecture.ref")
            return {**self.resolve(name).metadata(), "contract_version": CONTRACT_VERSION,
                    "original": bundle["original"],
                    "constraints": list(hooks.callbacks), "definition": saved, "definition_revision": revision,
                    "extraction": plain(EXTRACTION), "capabilities": list(CAPABILITIES)}

    def prepare(self, name, data, expected, replace=None):
        bundle, digest, saved, revision = self.load(name)
        if replace is not None and (data is None or type(replace) is not int or replace != revision or not revision):
            raise InvalidRequest("definition revision conflict", field="replace",
                                 category="revision_conflict", current=revision)
        if (data is not None or expected is not None) and expected != digest:
            raise InvalidRequest("architecture version mismatch", field="version",
                                 category="revision_conflict", current=digest)
        if data is not None:
            if not isinstance(data, dict) or "goal" not in data:
                raise InvalidRequest("missing definition goal", field="definition.goal", code="activation.definition")
            proposed = extract(bundle["original"], data)
            if replace is None and saved is not None and canonical(saved) != canonical(proposed):
                raise InvalidRequest("definition conflict", field="definition")
            if saved is None or replace is not None:
                revision += 1
            saved = proposed
        if saved is None:
            raise InvalidRequest("missing definition", field="definition", code="activation.definition")
        return {"architecture": {"name": self.resolve(name).qualified_name, "version": digest}, "bundle": bundle,
                "definition_revision": revision, "definition": saved}

    def publish(self, digest, definition, revision=1):
        # Link a complete file once. A concurrent winner can never be overwritten.
        self.cache.mkdir(parents=True, exist_ok=True)
        path = self.cache / f"{digest}.{revision}.json"
        with TemporaryDirectory(dir=self.cache) as tmp:
            source = Path(tmp, "definition")
            with source.open("wb") as stream:
                stream.write(canonical(definition).encode())
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(source, path)
            except FileExistsError:
                if canonical(decode(path.read_text(encoding="utf-8"))) != canonical(definition):
                    raise InvalidRequest("definition conflict", field="definition")
