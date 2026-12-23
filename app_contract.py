"""Authoring rules for the public Trellis app API. Older manifests keep the compatibility loader."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from .catalog import APP_SCHEMA, PUBLIC_FIELDS, CatalogError, read_json, resource, validate_binding
from .project import API_VERSION, Project, identifier

if TYPE_CHECKING:
    from .architecture import Application
    from .registry import Module


FORMAT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/v[1-9][0-9]*")


def release(document: dict, source: str) -> None:
    for field in ("version", "summary"):
        value = document.get(field)
        if not isinstance(value, str) or not value.strip():
            raise CatalogError(f"{source}: declare {field}")


def descriptor(data: dict, source: str, forbidden: set[str]) -> None:
    release(data, source)
    if data.get("trellis_api") != API_VERSION:
        raise CatalogError(f"{source}: declare trellis_api {API_VERSION}")
    legacy = data.keys() & forbidden
    if legacy:
        raise CatalogError(f"{source}: move architecture bindings out of this descriptor: {sorted(legacy)}")


def check_app(app: Application, *, strict: bool = False) -> None:
    if app.schema != APP_SCHEMA:
        if strict:
            raise CatalogError(f"application.json: migrate to schema_version {APP_SCHEMA} for strict checks")
        return
    descriptor(app.descriptor, "application.json", {"architecture", "settings"})
    if "contracts" in app.descriptor and app.contract_file != "contracts/formats.json":
        raise CatalogError("application.json: declare formats in contracts/formats.json")
    if strict:
        installed = {path.parent.name for path in app.modules.glob("*/module.json")}
        extra = installed.difference(app.module_ids)
        if extra:
            raise CatalogError(f"application.json: unregistered modules: {sorted(extra)}")


def check_module(module: Module, document: dict) -> None:
    descriptor(document, "module.json", {"roles"})
    if module.catalogs and module.catalogs != ["capabilities/public.json"]:
        raise CatalogError(f"{module.name}: use capabilities/public.json for public contracts")
    if not module.catalogs and any((module.root / path).exists() for path in ("capabilities/public.json", "bindings.json")):
        raise CatalogError(f"{module.name}: declare the public catalog in module.json")
    if "entry" in document and document["entry"] != "entry.md":
        raise CatalogError(f"{module.name}: task guidance belongs in entry.md")
    for key in module.tasks:
        spec = module.task(key)
        if "catalogs" in spec or "tools" not in spec:
            raise CatalogError(f"{key}: use tools to reference module capabilities or [] for guidance only")
    for fmt in module.formats:
        if not FORMAT.fullmatch(fmt):
            raise CatalogError(f"invalid format ID: {fmt}")


def check_capability(module: Module, item: dict) -> None:
    key = item["id"]
    release(item, key)
    if key in module.tasks:
        raise CatalogError(f"{key}: task ID conflicts with a published capability")
    if not module.guidance(item)["acceptance"]:
        raise CatalogError(f"{key}: declare acceptance at module or capability level")
    for direction in ("input", "output"):
        if direction not in item:
            raise CatalogError(f"{key}: declare {direction} ports, using an empty object if needed")
        for port, fmt in item[direction].items():
            if not FORMAT.fullmatch(fmt):
                raise CatalogError(f"{key}.{direction}.{port}: invalid format ID {fmt}")


def check_public_fields(item: dict) -> None:
    unknown = item.keys() - set(PUBLIC_FIELDS) - {"public"}
    if unknown:
        raise CatalogError(f"{item['id']}: unknown public fields: {sorted(unknown)}")


def load_bindings(module: Module) -> dict[str, dict]:
    try:
        document = read_json(resource(module.root, "bindings.json"))
    except CatalogError as exc:
        raise CatalogError(f"{module.name}: missing or unreadable bindings.json") from exc
    handlers = document.get("handlers")
    if (type(document.get("schema_version")) is not int or document["schema_version"] != 1
            or document.keys() != {"schema_version", "handlers"} or not isinstance(handlers, dict)):
        raise CatalogError(f"{module.name}: expected bindings.json with schema_version 1 and handlers")
    missing = module.published.keys() - handlers.keys()
    extra = handlers.keys() - module.published.keys()
    if missing or extra:
        raise CatalogError(f"{module.name}: missing bindings {sorted(missing)}, undeclared bindings {sorted(extra)}")
    for key, binding in handlers.items():
        validate_binding(key, binding)
        if binding.keys() - {"argv", "legacy_argv"}:
            raise CatalogError(f"{key}: unexpected binding fields")
    return handlers


def init_app(project: Project, name: str, module: str) -> Path:
    """Publish a runnable, isolated starter only once all files are present."""
    destination = project.apps / identifier(name)
    identifier(module)
    if destination.exists() or destination.is_symlink() or name in project.applications():
        raise CatalogError(f"application or destination already exists: {name}")
    project.apps.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=project.apps) as temp:
        stage = Path(temp) / name
        target = stage / "modules" / module
        shutil.copytree(Path(__file__).parent / "starter", target, ignore=shutil.ignore_patterns("__pycache__"))
        (stage / "contracts").mkdir()
        (target / "formats.json").rename(stage / "contracts/formats.json")
        config = {"schema_version": APP_SCHEMA, "trellis_api": API_VERSION, "version": "1.0.0", "id": name,
                  "contracts": "contracts/formats.json",
                  "summary": "对本地文稿进行行数统计。", "modules": [module]}
        (stage / "application.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stage.rename(destination)
    return destination
