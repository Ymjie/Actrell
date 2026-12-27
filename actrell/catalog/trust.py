"""Authorize the exact source bytes that the constraint loader will execute."""

import re

from ..kernel.errors import InvalidRequest, InvalidState
from ..kernel.storage import CONTRACT_VERSION, architecture_version
from ..kernel.values import decode
from .libraries import BUILTIN, Source, valid_name
from ..storage.atomic import locked, write_json


class Trust:
    def __init__(self, home):
        self.path = home / "trust" / CONTRACT_VERSION / "trust.json"

    def records(self):
        try:
            data = decode(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict) or any(
            not isinstance(versions, list) or any(not isinstance(v, str) for v in versions)
            for versions in data.values()
        ):
            raise InvalidState("invalid trust store")
        return data

    def update(self, name, version, revoke=False):
        if not isinstance(version, str) or not re.fullmatch("[0-9a-f]{64}", version):
            raise InvalidRequest("invalid architecture version", field="version")
        with locked(self.path.with_suffix(".lock")):
            data = self.records()
            versions = set(data.get(name, []))
            if revoke:
                versions.discard(version)
            else:
                versions.add(version)
            if versions:
                data[name] = sorted(versions)
            else:
                data.pop(name, None)
            write_json(self.path, data)
        return {"qualified_name": name, "version": version, "trusted": not revoke}

    def status(self, source):
        if not source.bundle["files"]:
            return "not_required"
        if source.qualified_name.startswith("builtin/"):
            return "builtin"
        return "trusted" if source.version in self.records().get(source.qualified_name, []) else "required"

    def extension(self, document):
        from ..runtime.extension import load

        bundle = document["bundle"]
        tasks = any("task" in r for r in document.get("definition", {}).get("participation", []))
        if bundle["files"]:
            name = document["architecture"]["name"]
            version = architecture_version(bundle)
            if version not in self.records().get(name, []):
                library, _, local = name.partition("/")
                if library == "builtin" and valid_name(local) and (BUILTIN / local / "ARCHITECTURE.md").is_file():
                    installed = Source.read(name, BUILTIN / local)
                    if installed.version == version:
                        return load(bundle["files"], tasks=tasks)
                raise InvalidRequest("authorization required", field="version", category="permission",
                                     code="architecture.trust_required", ref=name, version=version,
                                     files=sorted(bundle["files"]))
        return load(bundle["files"], tasks=tasks)
