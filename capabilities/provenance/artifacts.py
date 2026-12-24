"""WorkItem-local versions, dependency validation and actor-scoped visibility."""

import re
from functools import cached_property
from pathlib import Path

from ...kernel.errors import InvalidState, PermissionDenied
from ...kernel.storage import Fingerprints
from ..evidence.verdict import received

NAME = re.compile(r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*")


def artifact_name(value):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError(f"invalid artifact name {value!r}, use letters and digits joined with - or _ (rank_data)")
    return value


def overlaps(first, second):
    return first.is_relative_to(second) or second.is_relative_to(first)


class Artifacts:
    def __init__(self, work_item):
        self.work_item = work_item
        self.data = work_item.ext("provenance")
        self.items = self.data["artifacts"]
        self.latest = self.data["latest"]
        self.assignments = work_item.ext("delegation")["assignments"]
        self.files = Fingerprints()

    @cached_property
    def by_name(self):
        return {name.casefold(): name for name in [*self.latest, *self.data["expected"]]}

    def active_inputs(self, request):
        # A version explicitly replaced by this assignee is now history, not a live prerequisite.
        for ref in request["inputs"]:
            key = self.latest[self.items[ref]["name"]]
            if ref in request["supersede"] and self.items[key]["actor"] == request["assignment_id"]:
                yield key
                continue
            yield ref

    def publication_sources(self):
        """Use the same candidate versions for instructions and implicit source selection."""
        member = self.work_item.assignment
        refs = [ref for ref in member["inputs"] if ref not in member["supersede"]]
        if "use-child-outputs" in self.work_item.permissions:
            for ref in self.latest.values():
                item = self.items[ref]
                if ref not in member["inputs"] and item["actor"] != member["assignment_id"] and self.visible(item):
                    refs.append(ref)
        return refs

    def source_allowed(self, source, consumer):
        if source["actor"] == consumer or self.received(source):
            return True
        # A parent must be able to hand its own draft down while waiting for this child.
        request = self.assignments.get(consumer)
        parent = self.assignments.get(source["actor"])
        return bool(
            request
            and request["parent"] == source["actor"]
            and source["ref"] in request["inputs"]
            and (source["actor"] == "main" or parent and parent["status"] == "bound")
        )

    def output_location(self, raw):
        folder = self.work_item.assignment["output_dir"] if self.work_item.assignment else self.data["workspace"]
        if not folder:
            raise PermissionDenied("read-only assignment")
        root = Path(folder)
        try:
            path = (root / Path(raw).expanduser()).resolve()
            resolved_root = root.resolve()
        except RuntimeError as error:
            raise ValueError(f"cannot resolve path {raw} under output root {root}: {error}") from error
        if resolved_root != root or path == root or not path.is_relative_to(root):
            raise PermissionDenied(f"outside output root {root}: {raw}. Use a path relative to that root")
        return root, path

    def output_path(self, raw, *, directory=False):
        root, path = self.output_location(raw)
        if overlaps(path, self.work_item.host.project.state):
            raise PermissionDenied("reserved state directory")
        destination = self.work_item.ext("delivery")["delivery_dir"]
        if destination and overlaps(path, Path(destination)):
            raise PermissionDenied("reserved delivery location")
        for member in self.assignments.values():
            if (
                member["output_dir"]
                and member["parent"] == self.work_item.actor.id
                and overlaps(path, Path(member["output_dir"]))
            ):
                raise PermissionDenied("reserved for another assignment")
        if directory and path.exists() and not path.is_dir():
            raise ValueError("expected an output directory")
        for item in self.items.values():
            if overlaps(path, Path(item["path"])):
                raise ValueError(f"path already registered as {item['ref']}. Use a new file under {root}")
        return path

    def stale(self, refs):
        return self.issue(refs) is not None

    def issue(self, refs):
        pending = list(refs)
        if pending and "provenance" not in self.work_item.uses:
            return "version checks require provenance in uses"
        checked = set()
        while pending:
            ref = pending.pop()
            if ref in checked:
                continue
            checked.add(ref)
            item = self.items.get(ref)
            if not item:
                return f"unknown version: {ref}"
            if self.latest.get(item["name"]) != ref:
                return f"superseded version: {ref}"
            try:
                if self.files.digest(Path(item["path"])) != item["digest"]:
                    return f"changed file: {ref}"
            except (ValueError, OSError, RuntimeError):
                return f"missing or invalid file: {ref}"
            for source in item["sources"]:
                parent = self.items.get(source)
                if not parent or not self.source_allowed(parent, item["actor"]):
                    return f"unaccepted source: {source}"
                pending.append(source)
        return None

    def received(self, item):
        if item["actor"] == "main":
            return True
        request = self.assignments.get(item["actor"])
        return received(request, item)

    def visible(self, item):
        current = self.work_item.assignment
        if not current or item["ref"] in current["inputs"] or item["actor"] == current["assignment_id"]:
            return True
        child = self.assignments.get(item["actor"])
        return bool(
            child
            and child["parent"] == current["assignment_id"]
            and child["instance_id"] == current["instance_id"]
            and "use-child-outputs" in self.work_item.permissions
            and self.received(item)
            and not self.stale([item["ref"]])
        )

    def in_stage(self, item):
        stage = self.work_item.stage
        return item["original"] or item["stage"] == stage["id"] or item["ref"] in stage["inherited"]

    def require(self, ref):
        item = self.items.get(ref)
        if not item or not self.visible(item):
            if self.work_item.assignment:
                raise PermissionDenied(f"unknown or outside assignment: {ref}")
            raise InvalidState(f"unknown or outside assignment: {ref}", ref=ref)
        if not self.in_stage(item):
            raise InvalidState(f"not carried into this stage: {ref}", ref=ref, stage=self.work_item.stage["id"])
        if not self.source_allowed(item, self.work_item.actor.id):
            raise InvalidState(f"needs an accepted handoff listing {ref}", ref=ref, stage=self.work_item.stage["id"])
        if issue := self.issue([ref]):
            if self.work_item.assignment:
                raise InvalidState(f"stale artifact: {ref}", ref=ref, stage=self.work_item.stage["id"])
            raise InvalidState(f"stale artifact {ref}: {issue}", ref=ref, stage=self.work_item.stage["id"])
        return item

    def view(self, refs, *, brief=False):
        visible = {}

        def can_view(ref):
            if ref not in visible:
                item = self.items.get(ref)
                visible[ref] = item is not None and self.visible(item)
            return visible[ref]

        if refs and not all(can_view(ref) for ref in refs):
            raise PermissionDenied("unknown or outside assignment, use context for available versions")
        selection = {}
        for ref in refs or self.items:
            if not can_view(ref):
                continue
            item = self.items[ref]
            selection[ref] = {
                **({"actor": item["actor"]} if brief else item),
                "sources": [key for key in item["sources"] if can_view(key)],
                "stale": self.stale([ref]),
                "accepted": self.received(item),
            }
        if brief:
            return self.work_item.response(artifacts=selection)
        latest = {name: ref for name, ref in self.latest.items() if ref in selection}
        return self.work_item.response(artifacts=selection, latest=latest)
