"""Immutable compiled definitions and their independent compilation records."""

import re
from datetime import datetime, timezone
from pathlib import Path

from .reviews import approved, checked_checklist, verify_review
from .schema import extract
from ..interaction.advice import guidance_path, load_guidance
from ..kernel.errors import InvalidRequest, InvalidState, KernelError
from ..kernel.idempotency import signature
from ..kernel.payload import check_payload
from ..kernel.storage import CONTRACT_VERSION, definition_id
from ..kernel.values import canonical, decode
from ..storage.atomic import locked, write_json


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    try:
        return decode(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise InvalidState(str(error), code="definition.invalid", ref=path.name) from error
    except OSError as error:
        raise InvalidState("invalid definition data", code="definition.invalid", ref=path.name) from error


def checked_definition(data, *, has_code=False):
    if not isinstance(data, dict) or "goal" not in data:
        raise InvalidRequest("missing definition goal", field="definition.goal", code="activation.definition")
    check_payload(data, "definition", definition=True)
    if data.keys() & {"basis", "gaps", "review"}:
        raise InvalidRequest("审核材料须独立保存", code="field.unknown", rule_id="design.checklist",
                             field=sorted(data.keys() & {"basis", "gaps", "review"})[0])
    definition = extract(data, has_code=has_code)
    check_payload(definition, "definition", definition=True)
    return definition


def build(source, data, version):
    if version is None:
        raise InvalidRequest("提交 definition 时须指定已核对的架构版本", field="version", current=source.version)
    if version != source.version:
        raise InvalidRequest("architecture version mismatch", field="version",
                             category="revision_conflict", current=source.version)
    definition = checked_definition(data, has_code=bool(source.bundle["files"]))
    return {"architecture_version": version, "contract_version": CONTRACT_VERSION,
            "definition_id": definition_id(definition), "definition": definition}


def verify(source, item):
    if not isinstance(item, dict):
        raise InvalidRequest("contract version mismatch", code="definition.contract", expected=CONTRACT_VERSION)
    if item.get("architecture_version") != source.version:
        raise InvalidRequest("source mismatch", code="definition.stale", expected=source.version)
    checked = build(source, item.get("definition"), source.version)
    if item.get("contract_version") != checked["contract_version"]:
        raise InvalidRequest("contract version mismatch", code="definition.contract", expected=checked["contract_version"])
    if item.get("definition_id") != checked["definition_id"]:
        raise InvalidRequest("definition digest mismatch", code="definition.invalid", ref=item.get("definition_id"))
    return checked


def record(source, origin, model):
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise InvalidRequest("expected model name", field="model")
    provenance = {"time": timestamp(), "source": origin, "architecture": source.qualified_name,
                  "model": model}
    return {"provenance": provenance, "validation": {"structure": True,
            "pending": ["semantic_review"]}}


class Definitions:
    def __init__(self, home, source):
        self.home = home
        self.source = source
        self.root = home / "definitions" / CONTRACT_VERSION / source.version
        self.objects = self.root / "objects"
        self.records = self.root / "records"
        self.reviews = self.root / "reviews"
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

    def _history(self, item, path):
        try:
            rows = read_json(path)
            if not isinstance(rows, list) or not rows:
                raise InvalidState("empty review history")
            return [verify_review(self.source, item, row) for row in rows]
        except KernelError as error:
            raise InvalidState(str(error), code="definition.review_invalid", ref=path.name) from error

    def assessments(self, item):
        key = item["definition_id"]
        path = self.reviews / (key + ".json")
        if path.exists():
            return self._history(item, path)
        # A sidecar alone is not a published release.
        try:
            featured, rows = self._release()
        except KernelError:
            return []  # An invalid package cannot approve or prevent a fresh local review.
        return rows if featured and featured["definition_id"] == key else []

    def require_review(self, item):
        rows = self.assessments(item)
        if not rows or not approved(rows[-1]):
            raise InvalidRequest("候选尚未通过审核", code="definition.review_required",
                                 definition_id=item["definition_id"])
        return rows

    def _append(self, key, history, **data):
        row = {"architecture_version": self.source.version, "definition_id": key,
               "time": timestamp(), **data}
        self.reviews.mkdir(exist_ok=True)
        write_json(self.reviews / (key + ".json"), [*history, row])
        return row

    def assess(self, item, report, evidence):
        key = item["definition_id"]
        with locked(self.lock):
            history = self.assessments(item)
            previous = history[-1] if history else {}
            checklist = previous["checklist"] if history else checked_checklist(self.source, {})
            review = verify_review(self.source, item, {
                "architecture_version": self.source.version, "definition_id": key,
                "time": timestamp(), "checklist": checklist, "report": report, "evidence": evidence,
            })
            if previous.get("report") != review["report"] or previous.get("evidence") != evidence:
                self._append(key, history, checklist=checklist, report=review["report"], evidence=evidence)
        return {"definition_id": key, "approved": approved(review), "differences": report["differences"]}

    def save(self, artifact, event, checklist=None):
        key = artifact["definition_id"]
        path = self._path(key)
        with locked(self.lock):
            created = not path.exists()
            if not created and canonical(self.local(key)["definition"]) != canonical(artifact["definition"]):
                raise InvalidState("inconsistent object", code="definition.invalid", ref=key)
            if checklist is not None:
                history = self.assessments(artifact)
                if not history or history[-1]["checklist"] != checklist:
                    self._append(key, history, checklist=checklist)
            if created:
                self.objects.mkdir(exist_ok=True)
                write_json(path, {**artifact, **event})
            else:
                self.records.mkdir(exist_ok=True)
                write_json(self.records / path.name, [*self._records(key), event])
            return created

    def candidates(self, diagnostics):
        entries = []
        for path in sorted(self.objects.glob("d-*.json")):
            key = path.stem
            try:
                history = self.history(key)
                reviews = self.assessments(self.local(key))
            except KernelError as error:
                diagnostics.append({**error.violation, "definition_id": key})
                continue
            ready = bool(reviews) and approved(reviews[-1])
            entries.append({"definition_id": key, "compilations": len(history), **history[-1],
                            "approved": ready, "validation": {"structure": True,
                            "pending": [] if ready else ["semantic_review"]}})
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

    def select(self, key, expected):
        with locked(self.lock):
            self.require_review(self.local(key))
            history = self.selections()
            current = history[-1]["definition_id"] if history else None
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

    def _release(self):
        path = self.source.directory / "DEFINITION.json"
        if not path.exists():
            return None, []
        data = read_json(path)
        item = verify(self.source, data)
        if canonical(data) != canonical(item):
            raise InvalidState("发布定义含额外字段或未规范化", code="definition.invalid")
        return item, self._history(item, path.parent / "reviews" / (item["definition_id"] + ".json"))

    def packaged(self):
        item, history = self._release()
        if item and not approved(history[-1]):
            raise InvalidRequest("随包审核未通过", code="definition.review_required")
        return item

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
        if featured and not self._path(featured).exists():
            try:
                reviews = self.assessments(packaged)
            except KernelError as error:
                diagnostics.append({**error.violation, "definition_id": featured})
                reviews = []
            candidates.append({"definition_id": featured, "provenance": {"source": "package"},
                               "approved": bool(reviews) and approved(reviews[-1])})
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
        item = self.get(key)
        data = verify(self.source, item)
        directory = Path(output).expanduser().resolve()
        target = directory / "DEFINITION.json"
        lock = self.home / "exports" / signature("export", str(target))
        with locked(self.lock), locked(lock):
            reviews = self.require_review(item)
            if (directory / "ARCHITECTURE.md").exists():
                from ..kernel.storage import architecture_version
                from .libraries import read_bundle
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
            guidance = load_guidance(self.source.directory / "guidance", key)
            if "guidance_error" in guidance:
                raise InvalidRequest("无法导出损坏的指引", code="guidance.invalid", diagnostic=guidance["guidance_error"])
            directory.mkdir(parents=True, exist_ok=True)
            review_path = directory / "reviews" / (key + ".json")
            review_path.parent.mkdir(exist_ok=True)
            write_json(review_path, reviews)
            if directory != self.source.directory.resolve():
                advice_path = guidance_path(directory / "guidance", key)
                if "guidance" in guidance:
                    advice_path.parent.mkdir(exist_ok=True)
                    write_json(advice_path, {"rules": guidance["guidance"]})
                else:
                    advice_path.unlink(missing_ok=True)
            write_json(target, data)
        return {"definition_id": key, "output": str(target), "reviews": str(review_path)}

    def compare(self, left, right):
        before, after = (self.get(key)["definition"] for key in (left, right))
        return {"left": left, "right": right, **compare_definitions(before, after)}


def _differences(before, after):
    if isinstance(before, dict) and isinstance(after, dict):
        changes = {}
        for key in sorted(before.keys() | after.keys()):
            if key not in before:
                changes[key] = {"after": after[key]}
            elif key not in after:
                changes[key] = {"before": before[key]}
            elif canonical(before[key]) != canonical(after[key]):
                changes[key] = _differences(before[key], after[key])
        return changes
    return {"before": before, "after": after}


def compare_definitions(before, after):
    added = [name for name, field in after["inputs"].items()
             if field["required"] and not before["inputs"].get(name, {}).get("required")]
    return {"differences": _differences(before, after), "new_required_inputs": added}
