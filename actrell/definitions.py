"""Immutable compiled definitions and their independent compilation records."""

import re
from datetime import datetime, timezone

from .kernel.definition import extract
from .kernel.errors import InvalidRequest, InvalidState
from .kernel.idempotency import signature
from .kernel.storage import CONTRACT_VERSION, definition_id
from .kernel.values import canonical, decode
from .storage.atomic import locked, write_json


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    try:
        return decode(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise InvalidState("invalid definition data", code="definition.invalid", ref=path.name) from error


def build(source, data, version):
    if version != source.version:
        raise InvalidRequest("architecture version mismatch", field="version",
                             category="revision_conflict", current=source.version)
    if not isinstance(data, dict) or "goal" not in data:
        raise InvalidRequest("missing definition goal", field="definition.goal", code="activation.definition")
    definition = extract(source.bundle["original"], data)
    return {"architecture_version": version, "contract_version": CONTRACT_VERSION,
            "definition_id": definition_id(version, definition), "definition": definition}


def verify(source, item):
    if not isinstance(item, dict) or item.get("contract_version") != CONTRACT_VERSION:
        raise InvalidRequest("contract version mismatch", code="definition.contract", expected=CONTRACT_VERSION)
    if item.get("architecture_version") != source.version:
        raise InvalidRequest("source mismatch", code="definition.stale", expected=source.version)
    checked = build(source, item.get("definition"), source.version)
    if item.get("definition_id") != checked["definition_id"]:
        raise InvalidRequest("definition digest mismatch", code="definition.invalid", ref=item.get("definition_id"))
    return checked


def record(source, origin, model, interaction_version, callbacks):
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise InvalidRequest("expected model name", field="model")
    provenance = {"time": timestamp(), "source": origin, "architecture": source.qualified_name,
                  "model": model, "interaction_version": interaction_version}
    return {"provenance": provenance, "validation": {"structure": True,
            "validate_definition": "validate_definition" in callbacks, "pending": ["semantic_review"]}}


class Definitions:
    def __init__(self, home, source):
        self.source = source
        self.root = home / "definitions" / CONTRACT_VERSION / source.version
        self.objects = self.root / "objects"
        self.records = self.root / "records"
        self.lock = self.root / ".lock"
        index = signature("selection", source.qualified_name)
        self.selection = self.root / "selections" / (index + ".json")

    def _path(self, key):
        if not isinstance(key, str) or not re.fullmatch("d-[0-9a-f]{64}", key):
            raise InvalidRequest("invalid definition ID", code="definition.missing", field="definition_id", ref=key)
        return self.objects / (key + ".json")

    def local(self, key):
        path = self._path(key)
        if not path.is_file():
            raise InvalidRequest("unknown definition", code="definition.missing", field="definition_id", ref=key)
        item = read_json(path)
        artifact = verify(self.source, item)
        if artifact["definition_id"] != key:
            raise InvalidState("object ID mismatch", code="definition.invalid", ref=key)
        return {**artifact, "provenance": item["provenance"], "validation": item["validation"]}

    def history(self, key):
        item = self.local(key)
        path = self.records / (key + ".json")
        later = read_json(path) if path.exists() else []
        return [{"provenance": item["provenance"], "validation": item["validation"]}, *later]

    def save(self, artifact, event):
        key = artifact["definition_id"]
        path = self._path(key)
        with locked(self.lock):
            if path.exists():
                if canonical(self.local(key)["definition"]) != canonical(artifact["definition"]):
                    raise InvalidState("inconsistent object", code="definition.invalid", ref=key)
                self.records.mkdir(exist_ok=True)
                records = self.records / path.name
                history = read_json(records) if records.exists() else []
                write_json(records, [*history, event])
                return False
            self.objects.mkdir(exist_ok=True)
            write_json(path, {**artifact, **event})
            return True

    def candidates(self):
        entries = []
        for path in sorted(self.objects.glob("d-*.json")):
            key = path.stem
            history = self.history(key)
            entries.append({"definition_id": key, "compilations": len(history), **history[-1]})
        return entries

    def selections(self):
        history = read_json(self.selection) if self.selection.exists() else []
        if not isinstance(history, list) or any(
            not isinstance(entry, dict) or entry.get("revision") != i or
            entry.get("qualified_name") != self.source.qualified_name or "definition_id" not in entry
            for i, entry in enumerate(history, 1)
        ):
            raise InvalidState("invalid selection history", code="definition.invalid", ref=self.source.qualified_name)
        return history

    def select(self, key, expected, *, first=False):
        with locked(self.lock):
            self.local(key)
            history = self.selections()
            current = history[-1]["definition_id"] if history else None
            if first and current == key:
                return history[-1]
            if type(expected) is not int or len(history) != expected:
                raise InvalidRequest("selection revision conflict", field="revision", category="revision_conflict",
                                     code="definition.conflict", ref=self.source.qualified_name,
                                     current=current, revision=len(history), candidate=key)
            if current == key:
                return history[-1]
            entry = {"qualified_name": self.source.qualified_name, "definition_id": key,
                     "time": timestamp(), "revision": len(history) + 1}
            self.selection.parent.mkdir(exist_ok=True)
            write_json(self.selection, [*history, entry])
            return entry
