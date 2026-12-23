"""Public task IDs and named materials for hosts. Physical paths stay in the registry."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .app_contract import check_app
from .architecture import Application, Architecture
from .project import Project, identifier
from .catalog import CatalogError
from .registry import Module, discover


LOCAL_DOCUMENT = re.compile(r"\[([^\]\n]+)\]\(([^\s():?#]+\.(?:md|json))\)")


def application(name: str, project: Project | None = None, architecture: Architecture | None = None) -> Application:
    project = project or Project()
    root = project.applications().get(identifier(name))
    if root is None:
        raise CatalogError(f"unknown application: {name}")
    app = Application(root, project=project, architecture=architecture)
    check_app(app)
    return app


def tasks(project: Project | None = None) -> dict[str, str]:
    project = project or Project()
    result = {}
    for name, root in project.applications().items():
        app = Application(root, project=project)
        check_app(app)
        for module_name in discover(app):
            module = Module(module_name, app)
            for key in module.tasks:
                result[f"{name}:{module_name}:{key}"] = module.task(key)["title"]
    return result


def task_id(context: dict[str, Any]) -> str:
    return ":".join(context[key] for key in ("application", "module", "task"))


def resolve(task_id: str, project: Project | None = None, architecture: Architecture | None = None) -> tuple[Module, str]:
    if not isinstance(task_id, str) or task_id.count(":") != 2:
        raise CatalogError("expected a task ID from tasks")
    name, module_name, key = task_id.split(":")
    module = Module(module_name, application(name, project, architecture))
    module.task(key)
    return module, key


class Resources:
    """A host can address only registered materials or templates by name."""

    def __init__(self, module: Module, *, materials=None, assets=None):
        self.module = module
        if materials is None:
            materials = {identifier(k): module.public_file(v, "references") for k, v in module.materials.items()}
        if assets is None:
            assets = {f"resource-{i}": module.public_file(v, "assets") for i, v in enumerate(module.resources, 1)}
        if materials.keys() & assets.keys():
            raise CatalogError("material and resource names overlap")
        self.materials = materials
        self.assets = assets
        self.aliases = {path: name for name, path in {**materials, **assets}.items()}

    def index(self) -> dict:
        return {"materials": list(self.materials), "resources": {k: p.name for k, p in self.assets.items()},
                "module_id": f"{self.module.application.name}:{self.module.name}"}

    def _text(self, path: Path) -> str:
        text = path.read_text(encoding="utf-8")
        if path.suffix != ".md":
            return text
        if text.startswith("---\n"):
            _, end, body = text[4:].partition("\n---\n")
            if end:
                text = body.lstrip("\n")

        def reference(match: re.Match) -> str:
            # Only published documents have a host address. A link grants no extra access.
            label, target = match.groups()
            alias = self.aliases.get(Path(os.path.normpath(path.parent / target)))
            return f"{label} (`{alias}`)" if alias else label

        return LOCAL_DOCUMENT.sub(reference, text)

    def read(self, name: str) -> str:
        path = self.materials.get(name) or self.assets.get(name)
        if path is None:
            raise CatalogError(f"unknown material {name}. Available names: {sorted(self.materials)}")
        try:
            return self._text(path)
        except UnicodeDecodeError as exc:
            raise CatalogError(f"use export for binary resource: {name}") from exc

    def export(self, name: str, destination: Path) -> Path:
        if name not in self.assets:
            raise CatalogError(f"unknown task resource: {name}")
        target = destination.expanduser().absolute()
        target.parent.mkdir(parents=True, exist_ok=True)
        # Publish only a complete copy. A concurrent writer keeps its destination.
        with self.assets[name].open("rb") as source, tempfile.NamedTemporaryFile(dir=target.parent) as output:
            shutil.copyfileobj(source, output)
            output.flush()
            os.link(output.name, target)
        return target


class TaskView(Resources):
    """Expose only the selected instructions and the task's declared resources."""

    def __init__(self, module: Module, key: str, role: str | None = None):
        context = module.context(key, role)
        self.context = context
        self.commands = module.architecture.driver.commands()
        materials = {name: Path(context[name]) for name in ("guide", "acceptance") if name in context}
        if role is None:
            materials.update({key: Path(path) for key, path in module.architecture.guides.items()})
        for alias, path in module.materials.items():
            materials.setdefault(alias, module.public_file(path, "references"))
        assets = {f"resource-{index}": Path(path) for index, path in enumerate(context["resources"], 1)}
        super().__init__(module, materials=materials, assets=assets)

    def describe(self) -> dict[str, Any]:
        context = self.context
        guidance = {
            key.removesuffix("_file"): self._text(Path(context[key]))
            for key in ("entry", "role_file", "protocol", "handoff") if key in context
        }
        return {
            "id": task_id(context),
            "execution": "registered_tools" if context["tools"] else "reference_only",
            "policies": self.module.policies, "criteria": self.module.acceptance,
            "title": context["title"], "roles": context["roles"], "tools": context["tools"],
            "instructions": guidance, "commands": list(self.commands),
            **self.index(),
        }
