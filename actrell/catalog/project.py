"""Single-file declarations scoped to one project, without executable extensions."""

from contextlib import nullcontext

from .definitions import checked_definition, read_json
from .libraries import valid_name
from ..kernel.errors import InvalidRequest
from ..kernel.idempotency import signature
from ..kernel.storage import PROJECT_DIR, architecture_version, definition_id
from ..storage.atomic import locked, write_json


def declaration(name, data):
    definition = checked_definition(data, "")
    # Keep the existing snapshot format. The description is derived, and the
    # source version covers even changes to fields and transition targets.
    bundle = {"original": "\n".join([definition["goal"], *definition["rules"]]),
              "files": {}, "guides": {}, "requirements": "",
              "declaration": signature("declaration", definition)}
    version = architecture_version(bundle)
    return {"architecture": {"name": name, "version": version}, "bundle": bundle,
            "definition": definition, "definition_id": definition_id(version, definition),
            "definition_revision": 0}


class ProjectLibrary:
    def __init__(self, root):
        self.directory = root / ".actrell" / PROJECT_DIR / "architectures"

    def path(self, name):
        local = name.removeprefix("project/")
        if not valid_name(local) or len(local.encode()) > 220 or ":" in local:
            raise InvalidRequest("使用 project/名称，名称须为单个文件名", field="name")
        path = self.directory / (local + ".json")
        if path.is_symlink() or self.directory.resolve() != self.directory:
            raise InvalidRequest("项目架构须位于当前项目目录", field="name")
        return path

    def load(self, name, version=None, key=None):
        path = self.path(name)
        if not path.exists():
            raise InvalidRequest("项目中缺少该架构，请用 name、definition 和 inputs 创建",
                                 field="name", code="project.missing", name=name)
        binding = declaration(name, read_json(path))
        self.check_version(binding, version)
        if key is not None and key != binding["definition_id"]:
            raise InvalidRequest("项目定义已变化", field="definition_id", code="definition.stale",
                                 current=binding["definition_id"])
        return binding

    @staticmethod
    def check_version(binding, version):
        current = binding["architecture"]["version"] if binding else None
        if version is not None and version != current:
            raise InvalidRequest("请核对项目中的最新定义", field="version", code="project.conflict",
                                 category="revision_conflict", current=current)

    def publish(self, binding, version, *, preview):
        name = binding["architecture"]["name"]
        path = self.path(name)
        # Preview is read-only, including on a completely empty project.
        with nullcontext() if preview else locked(self.directory / ".lock"):
            existing = self.load(name) if path.exists() else None
            self.check_version(existing, version)
            if existing:
                if existing["definition_id"] == binding["definition_id"]:
                    return
                if version is None:
                    raise InvalidRequest("同名架构内容不同，请另取名称或核对后带原 version 修订",
                                         field="name", code="project.conflict", current=existing["architecture"]["version"])
            if not preview:
                write_json(path, binding["definition"])

    def describe(self, name, *, detail=True):
        item = self.load(name)
        result = {"library": "project", "name": name.split("/", 1)[1], "qualified_name": name,
                  "goal": item["definition"]["goal"], "version": item["architecture"]["version"],
                  "has_code": False, "trust_status": "not_required"}
        if detail:
            result.update(path=str(self.path(name)), definition=item["definition"],
                          definition_id=item["definition_id"], definition_source="project")
        return result

    def listing(self):
        items, diagnostics = [], []
        for path in sorted(self.directory.glob("*.json")):
            name = "project/" + path.stem
            try:
                items.append(self.describe(name, detail=False))
            except (ValueError, OSError) as error:
                diagnostics.append({"code": "architecture.invalid", "ref": name, "reason": str(error)})
        return {"architectures": items, "diagnostics": diagnostics}
