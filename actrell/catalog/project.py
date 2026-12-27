"""File-authored project architectures and immutable, content-addressed revisions."""

import re

from .definitions import checked_definition, read_json, timestamp
from .libraries import valid_name
from .schema import capabilities, flow_diagnostics
from ..kernel.errors import InvalidRequest, InvalidState, KernelError
from ..kernel.idempotency import signature
from ..kernel.storage import PROJECT_DIR, architecture_version, definition_id
from ..storage.atomic import locked, write_json


def declaration(name, data):
    definition = checked_definition(data, "")
    bundle = {"original": "\n".join([definition["goal"], *definition["rules"]]),
              "files": {}, "guides": {}, "requirements": "",
              "declaration": signature("declaration", definition)}
    version = architecture_version(bundle)
    return {"architecture": {"name": name, "version": version}, "bundle": bundle,
            "definition": definition, "definition_id": definition_id(version, definition),
            "definition_revision": 0}


class ProjectLibrary:
    def __init__(self, root):
        folder = root / ".actrell" / PROJECT_DIR
        self.directory = folder / "architectures"
        self.history = folder / "history"
        self.lock = folder / ".architectures.lock"

    def path(self, name):
        local = name.removeprefix("project/")
        if not name.startswith("project/") or not valid_name(local) or len(local.encode()) > 220 or ":" in local:
            raise InvalidRequest("使用 project/名称，名称须为单个文件名", field="name")
        path = self.directory / (local + ".json")
        if path.is_symlink() or self.directory.resolve() != self.directory:
            raise InvalidRequest("项目架构须位于当前项目目录", field="name")
        return path

    def load(self, name, version=None, key=None):
        path = self.path(name)
        if not path.exists():
            raise InvalidRequest("请先编写项目架构文件", field="name", code="project.missing", path=str(path))
        try:
            binding = declaration(name, read_json(path))
        except KernelError as error:
            error.violation["parameters"]["path"] = str(path)
            raise
        current = binding["architecture"]["version"]
        if version is not None and version != current:
            raise InvalidRequest("请核对当前架构文件", field="version", code="project.conflict",
                                 category="revision_conflict", current=current)
        if key is not None and key != binding["definition_id"]:
            raise InvalidRequest("项目定义已变化", field="definition_id", code="definition.stale",
                                 current=binding["definition_id"])
        return binding

    def _folder(self, name):
        folder = self.history / self.path(name).stem
        if folder.resolve() != folder:
            raise InvalidRequest("架构历史须位于项目目录", field="name")
        return folder

    def _store(self, binding):
        identity = binding["architecture"]
        folder = self._folder(identity["name"])
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (identity["version"] + ".json")
        if not path.exists():
            write_json(path, {"time": timestamp(), "definition": binding["definition"]})

    def archive(self, binding):
        with locked(self.lock):
            self._store(binding)

    def snapshot(self, name, version):
        if not isinstance(version, str) or not re.fullmatch("[0-9a-f]{64}", version):
            raise InvalidRequest("需要完整内容版本", field="version")
        path = self._folder(name) / (version + ".json")
        if not path.exists():
            return self.load(name, version)
        if path.is_symlink():
            raise InvalidState("invalid history path")
        item = read_json(path)
        if not isinstance(item, dict) or not isinstance(item.get("time"), str):
            raise InvalidState("invalid history entry")
        binding = declaration(name, item.get("definition"))
        if binding["architecture"]["version"] != version:
            raise InvalidState("架构历史内容与版本不符")
        return {**binding, "time": item["time"]}

    def versions(self, name):
        rows = []
        for path in self._folder(name).glob("*.json"):
            item = self.snapshot(name, path.stem)
            rows.append({"version": path.stem, "time": item["time"], "goal": item["definition"]["goal"]})
        return sorted(rows, key=lambda row: row["time"], reverse=True)

    def replace(self, name, candidate, version):
        """Only file writers taking this lock participate in compare-and-replace."""
        target = self.path(name)
        source = self.path(candidate)
        with locked(self.lock):
            before = self.load(name, version)
            data = read_json(source)
            after = declaration(name, data)
            self._store(before)
            write_json(target, data)
            self._store(after)
        return {**after["architecture"], "definition_id": after["definition_id"],
                "diagnostics": flow_diagnostics(after["definition"])}

    def describe(self, name, *, detail=True, item=None):
        item = item or self.load(name)
        result = {"library": "project", "name": name.split("/", 1)[1], "qualified_name": name,
                  "goal": item["definition"]["goal"], "version": item["architecture"]["version"],
                  "has_code": False, "trust_status": "not_required", **capabilities(item["definition"])}
        if detail:
            result.update(path=str(self.path(name)), definition=item["definition"],
                          definition_id=item["definition_id"], definition_source="project",
                          diagnostics=flow_diagnostics(item["definition"]))
        return result
