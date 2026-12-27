"""User-owned architecture sources, independent of project storage."""

import os
from dataclasses import dataclass
from pathlib import Path

from .definitions import Definitions
from .schema import capabilities, matches
from ..kernel.errors import DeclarationError, InvalidRequest
from ..kernel.storage import architecture_version
from ..kernel.values import decode

BUILTIN = Path(__file__).resolve().parents[1] / "architectures"


def user_home():
    return Path(os.environ.get("ACTRELL_HOME") or "~/.actrell").expanduser().resolve()


def valid_name(value):
    return (isinstance(value, str) and value.strip() == value and value not in ("", ".", "..")
            and "/" not in value and chr(92) not in value and value.isprintable())


def read_bundle(directory):
    original = (directory / "ARCHITECTURE.md").read_bytes().decode("utf-8")
    if not original.strip():
        raise DeclarationError("empty ARCHITECTURE.md")
    module = directory / "architecture.py"
    package = directory / "architecture"
    files = {}
    if package.exists() or package.is_symlink():
        if module.exists() or module.is_symlink() or not (package / "__init__.py").is_file():
            raise DeclarationError("ambiguous or incomplete architecture package")
        paths = sorted(package.rglob("*.py"))
    elif module.exists() or module.is_symlink():
        paths = [module]
    else:
        paths = []
    for path in paths:
        files[path.relative_to(directory).as_posix()] = path.read_bytes().decode("utf-8")
    guides = {path.relative_to(directory).as_posix(): path.read_text(encoding="utf-8")
              for path in sorted((directory / "references").rglob("*.md"))}
    requirements = directory / "requirements.txt"
    return {"original": original, "files": files, "guides": guides,
            "requirements": requirements.read_text(encoding="utf-8") if requirements.is_file() else ""}


@dataclass(frozen=True)
class Source:
    qualified_name: str
    directory: Path
    bundle: dict
    version: str

    @classmethod
    def read(cls, name, directory):
        bundle = read_bundle(directory)
        return cls(name, directory, bundle, architecture_version(bundle))

    def metadata(self):
        library, name = self.qualified_name.split("/")
        return {"library": library, "name": name, "qualified_name": self.qualified_name,
                "version": self.version, "has_code": bool(self.bundle["files"])}


class Libraries:
    def __init__(self, project=None):
        self.home = user_home()
        self.roots = {"builtin": BUILTIN, "user": self.home / "architectures"}
        self.project = project
        if project:
            self.roots["project"] = project.directory
        self.diagnostics = []
        path = self.home / "config.json"
        try:
            settings = decode(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            self.diagnostics.append({"code": "library.config", "reason": str(error)})
            return
        if not isinstance(settings, dict) or not isinstance(settings.get("libraries", {}), dict):
            self.diagnostics.append({"code": "library.config", "field": "libraries"})
            return
        registered = {root.resolve() for root in self.roots.values()}
        for name, value in settings.get("libraries", {}).items():
            try:
                if not valid_name(name) or name in self.roots or name == "project":
                    raise ValueError("invalid or reserved library name")
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("invalid library path")
                directory = (self.home / Path(value).expanduser()).resolve()
                if directory in registered:
                    raise ValueError("duplicate library path")
                registered.add(directory)
                self.roots[name] = directory
            except (OSError, ValueError, RuntimeError) as error:
                self.diagnostics.append({"code": "library.config", "library": name, "reason": str(error)})

    def scan(self, *, project_only=False):
        entries = {}
        diagnostics = [] if project_only else self.diagnostics.copy()
        for library, root in self.roots.items():
            if project_only and library != "project":
                continue
            try:
                if library == "project":
                    for path in sorted(root.glob("*.json")):
                        entries["project/" + path.stem] = path
                    continue
                if library in ("user", "builtin") and not root.exists():
                    continue
                for directory in sorted(root.iterdir()):
                    if valid_name(directory.name) and (directory / "ARCHITECTURE.md").is_file():
                        entries[library + "/" + directory.name] = directory
            except OSError as error:
                diagnostics.append({"code": "library.unavailable", "library": library, "reason": str(error)})
        return entries, diagnostics

    def locate(self, name):
        entries, diagnostics = self.scan()
        matches = [key for key in entries if name in (key, key.split("/")[1])]
        if not matches:
            raise InvalidRequest("unknown architecture", field="name", code="architecture.missing",
                                 ref=name, diagnostics=diagnostics)
        if len(matches) > 1:
            raise InvalidRequest("ambiguous architecture", field="name", code="architecture.ambiguous",
                                 ref=name, choices=matches)
        key = matches[0]
        return key, entries[key]

    def qualify(self, name):
        if not isinstance(name, str):
            raise InvalidRequest("expected an architecture name", field="name")
        return name if "/" in name else self.locate(name)[0]

    def resolve(self, name):
        key, path = self.locate(name)
        if key.startswith("project/"):
            raise InvalidRequest("项目声明用 start 直接启动，架构包管理命令需要指定包名",
                                 code="project.declaration", field="name", ref=key)
        return Source.read(key, path)

    def listing(self, trust=None, *, project_only=False, query=None):
        entries, diagnostics = self.scan(project_only=project_only)
        items = []
        for key, path in entries.items():
            try:
                if key.startswith("project/"):
                    binding = self.project.load(key)
                    item = self.project.describe(key, detail=False, item=binding)
                    if not query or matches(query, item, binding["definition"]):
                        items.append(item)
                    continue
                source = Source.read(key, path)
                item = source.metadata()
                if trust:
                    item["trust_status"] = trust.status(source)
                store = Definitions(self.home, source)
                history = store.selections()
                selected = store.local(history[-1]["definition_id"]) if history else store.packaged()
                definition = selected["definition"] if selected else None
                if definition:
                    item.update(goal=definition["goal"], **capabilities(definition))
                if not query or matches(query, item, definition):
                    items.append(item)
            except (OSError, ValueError) as error:
                diagnostics.append({"code": "architecture.invalid", "ref": key, "reason": str(error)})
        result = {"architectures": items, "diagnostics": diagnostics}
        if self.project:
            result["directory"] = str(self.project.directory)
        return result
