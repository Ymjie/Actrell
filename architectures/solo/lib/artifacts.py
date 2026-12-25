"""Version dependencies and file ownership in one workspace."""

import re
from functools import cached_property
from pathlib import Path

from ....kernel.errors import InvalidState, PermissionDenied
from .fingerprints import Fingerprints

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
        self.state = work_item.state
        self.items = self.state["artifacts"]
        self.latest = self.state["latest"]
        self.files = Fingerprints()

    @cached_property
    def by_name(self):
        return {name.casefold(): name for name in [*self.latest, *self.state["expected"]]}

    def output_location(self, raw):
        root = Path(self.state["workspace"])
        try:
            path = (root / Path(raw).expanduser()).resolve()
            resolved_root = root.resolve()
        except RuntimeError as error:
            raise ValueError(f"cannot resolve path {raw} under output root {root}: {error}") from error
        if resolved_root != root or path == root or not path.is_relative_to(root):
            raise PermissionDenied(f"outside output root {root}: {raw}. Use a path relative to that root")
        return root, path

    def output_path(self, raw):
        root, path = self.output_location(raw)
        if overlaps(path, self.work_item.host.project.state):
            raise PermissionDenied("reserved state directory")
        destination = self.work_item.state["delivery_dir"]
        if destination and overlaps(path, Path(destination)):
            raise PermissionDenied("reserved delivery location")
        for item in self.items.values():
            if overlaps(path, Path(item["path"])):
                raise ValueError(f"path already registered as {item['ref']}. Use a new file under {root}")
        return path

    def stale(self, refs):
        return self.issue(refs) is not None

    def issue(self, refs):
        pending = list(refs)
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
            pending.extend(item["sources"])
        return None

    def require(self, ref):
        if issue := self.issue([ref]):
            raise InvalidState(f"stale artifact {ref}: {issue}", ref=ref)
        return self.items[ref]

    def view(self, refs, *, brief=False):
        selection = {}
        for ref in refs or self.items:
            if ref not in self.items:
                raise InvalidState(f"unknown version: {ref}", ref=ref)
            item = self.items[ref]
            details = {"actor": item["actor"], "sources": item["sources"]} if brief else item
            selection[ref] = {**details, "stale": self.stale([ref]), "accepted": True}
        if brief:
            return self.work_item.response(artifacts=selection)
        latest = {name: ref for name, ref in self.latest.items() if ref in selection}
        return self.work_item.response(artifacts=selection, latest=latest)
