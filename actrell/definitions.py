"""Immutable compiled definitions and their independent compilation records."""

import re
from pathlib import Path
from datetime import datetime, timezone

from .kernel.definition import extract
from .kernel.errors import InvalidRequest, InvalidState, KernelError
from .kernel.changes import SCHEMAS, permission
from .kernel.idempotency import signature
from .kernel.storage import CONTRACT_VERSION, definition_id
from .kernel.payload import check_payload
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
    check_payload(data, "definition", definition=True)
    definition = extract(source.bundle["original"], data)
    check_payload(definition, "definition", definition=True)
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
        self.home = home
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
        if not isinstance(item.get("provenance"), dict) or not isinstance(item.get("validation"), dict):
            raise InvalidState("missing compilation record", code="definition.invalid", ref=key)
        return {**artifact, "provenance": item["provenance"], "validation": item["validation"]}

    def _records(self, key):
        path = self.records / (key + ".json")
        rows = read_json(path) if path.exists() else []
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("provenance"), dict)
            or not isinstance(row.get("validation"), dict) for row in rows
        ):
            raise InvalidState("invalid compilation history", code="definition.invalid", ref=key)
        return rows

    def history(self, key):
        item = self.local(key)
        return [{"provenance": item["provenance"], "validation": item["validation"]}, *self._records(key)]

    def save(self, artifact, event):
        key = artifact["definition_id"]
        path = self._path(key)
        with locked(self.lock):
            if path.exists():
                if canonical(self.local(key)["definition"]) != canonical(artifact["definition"]):
                    raise InvalidState("inconsistent object", code="definition.invalid", ref=key)
                self.records.mkdir(exist_ok=True)
                write_json(self.records / path.name, [*self._records(key), event])
                return False
            self.objects.mkdir(exist_ok=True)
            write_json(path, {**artifact, **event})
            return True

    def candidates(self, diagnostics):
        entries = []
        for path in sorted(self.objects.glob("d-*.json")):
            key = path.stem
            try:
                history = self.history(key)
            except KernelError as error:
                diagnostics.append({**error.violation, "definition_id": key})
                continue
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

    def packaged(self):
        path = self.source.directory / "DEFINITION.json"
        if path.exists():
            return verify(self.source, read_json(path))
        return None

    def get(self, key):
        if self._path(key).is_file():
            return self.local(key)
        packaged = self.packaged()
        if packaged and packaged["definition_id"] == key:
            return packaged
        raise InvalidRequest("unknown definition", code="definition.missing", field="definition_id", ref=key)

    def inspect_package(self):
        try:
            return self.packaged(), []
        except KernelError as error:
            return None, [{**error.violation, "source": "package"}]

    def summary(self, *, with_definition=False):
        history = self.selections()
        local = history[-1]["definition_id"] if history else None
        packaged, diagnostics = self.inspect_package()
        featured = packaged["definition_id"] if packaged else None
        candidates = self.candidates(diagnostics)
        if featured and all(item["definition_id"] != featured for item in candidates):
            candidates.append({"definition_id": featured, "provenance": {"source": "package"}})
        origin = "local" if local else "package" if featured else None
        summary = {"candidates": candidates, "history": history, "revision": len(history),
                   "selected": local or featured, "definition_source": origin, "featured": featured,
                   "diagnostics": diagnostics}
        if with_definition:
            item = self.local(local) if local else packaged
            summary["definition"] = item["definition"] if item else None
        return summary

    def export(self, key, output, overwrite):
        if not output:
            raise InvalidRequest("missing output directory", field="output")
        data = verify(self.source, self.get(key))
        directory = Path(output).expanduser().resolve()
        target = directory / "DEFINITION.json"
        lock = self.home / "exports" / signature("export", str(target))
        with locked(lock):
            if (directory / "ARCHITECTURE.md").exists():
                from .libraries import read_bundle
                from .kernel.storage import architecture_version
                if architecture_version(read_bundle(directory)) != self.source.version:
                    raise InvalidRequest("target source mismatch", code="definition.stale", expected=self.source.version)
            if target.exists():
                existing = read_json(target)
                current = existing.get("definition_id") if isinstance(existing, dict) else None
                if not current or current != overwrite:
                    raise InvalidRequest("export version conflict", category="revision_conflict",
                                         code="definition.overwrite", current=current, field="overwrite")
            elif overwrite is not None:
                raise InvalidRequest("missing export target", category="revision_conflict", field="overwrite")
            directory.mkdir(parents=True, exist_ok=True)
            write_json(target, data)
        return {"definition_id": key, "output": str(target)}

    def compare(self, left, right):
        before, after = (self.get(key)["definition"] for key in (left, right))
        groups = {}
        for field in sorted(before.keys() | after.keys()):
            a, b = before.get(field), after.get(field)
            if canonical(a) == canonical(b):
                continue
            if isinstance(a, dict) and isinstance(b, dict):
                groups[field] = {key: {"before": a.get(key), "after": b.get(key)}
                                 for key in sorted(a.keys() | b.keys()) if canonical(a.get(key)) != canonical(b.get(key))}
            else:
                groups[field] = {"before": a, "after": b}
        grants = {}
        for intent in SCHEMAS:
            old, new = permission(before, intent), permission(after, intent)
            if old != new:
                grants[intent] = {"before": old, "after": new}
        added = [name for name, field in after["inputs"].items()
                 if field["required"] and not before["inputs"].get(name, {}).get("required")]
        return {"left": left, "right": right, "differences": groups,
                "effective_permissions": grants, "new_required_inputs": added}
