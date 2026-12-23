"""Authoring rules for the public Trellis app API. Older manifests keep the compatibility loader."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from .catalog import CatalogError, read_json, resource
from .project import API_VERSION, Project, identifier
from .registry import Module


FORMAT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/v[1-9][0-9]*")


def release(document: dict, source: str) -> None:
    for field in ("version", "summary"):
        value = document.get(field)
        if not isinstance(value, str) or not value.strip():
            raise CatalogError(f"{source}: declare {field}")


def descriptor(path: Path, forbidden: set[str]) -> dict:
    data = read_json(path)
    release(data, path.name)
    if data.get("trellis_api") != API_VERSION:
        raise CatalogError(f"{path.name}: declare trellis_api {API_VERSION}")
    legacy = data.keys() & forbidden
    if legacy:
        raise CatalogError(f"{path.name}: move architecture bindings out of this descriptor: {sorted(legacy)}")
    return data


def check_app(root: Path) -> None:
    document = descriptor(root / "application.json", {"architecture", "settings"})
    if "modules" not in document:
        raise CatalogError("application.json: declare modules")


def check_module(module: Module) -> None:
    document = descriptor(module.root / "module.json", {"roles"})
    if module.tasks and "entry" not in document:
        raise CatalogError("module.json: declare an entry for task guidance")
    for key in module.tasks:
        spec = module.task(key)
        if key in module.published:
            raise CatalogError(f"{key}: task ID conflicts with a published capability")
        if "catalogs" in spec or "tools" not in spec:
            raise CatalogError(f"{key}: use tools to reference module capabilities or [] for guidance only")
    for fmt, alias in module.formats.items():
        if not FORMAT.fullmatch(fmt):
            raise CatalogError(f"invalid format ID: {fmt}")
        path = resource(module.root, module.materials[alias])
        if not path.read_text(encoding="utf-8").strip():
            raise CatalogError(f"{fmt}: provide a readable contract in {alias}")
    for key, item in module.published.items():
        release(item, key)
        if not module.guidance(item)["acceptance"]:
            raise CatalogError(f"{key}: declare acceptance at module or capability level")
        for direction in ("input", "output"):
            if direction not in item:
                raise CatalogError(f"{key}: declare {direction} ports, using an empty object if needed")
            for port, fmt in item[direction].items():
                if not FORMAT.fullmatch(fmt) or fmt not in module.application.contracts:
                    raise CatalogError(f"{key}.{direction}.{port}: declare {fmt} in the application's versioned contracts")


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
        config = {"schema_version": 1, "trellis_api": API_VERSION, "version": "1.0.0", "id": name,
                  "contracts": "contracts/formats.json",
                  "summary": "对本地文稿进行行数统计。", "modules": "modules"}
        (stage / "application.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stage.rename(destination)
    return destination
