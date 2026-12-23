"""Project locations and compatibility. Importing a driver is an activation step."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .catalog import CAPABILITY_ID_RE, CatalogError, read_json, resource


ROOT = Path(__file__).resolve().parent.parent
ARCHITECTURES = Path(__file__).resolve().parent / "architectures"
API_VERSION = 1


def identifier(value: str) -> str:
    if not isinstance(value, str) or not CAPABILITY_ID_RE.fullmatch(value):
        raise CatalogError(f"invalid identifier: {value!r}")
    return value


def names(values, label: str) -> list[str]:
    if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip() for x in values):
        raise CatalogError(f"{label} must be a list of non-empty strings")
    return values


def version(config: dict, label: str) -> str:
    api = config.get("trellis_api", 1)
    if type(api) is not int or api != API_VERSION:
        raise CatalogError(f"{label}: incompatible Trellis API: {api}")
    value = config.get("version", "1")
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{label}: invalid version")
    return value


class Project:
    def __init__(self, root: Path = ROOT):
        self.root = root.expanduser().resolve(strict=True)
        self.state = self.root / ".trellis"
        config_file = self.state / "config.json"
        config = read_json(config_file) if config_file.exists() else {}
        keys = {"schema_version", "apps", "architectures", "default_architecture", "settings", "hosts", "legacy_settings"}
        schema = config.get("schema_version", 1)
        if config.keys() - keys or type(schema) is not int or schema != 1:
            raise CatalogError(f"invalid project configuration: {config_file}")
        self.apps = self.directory(config.get("apps", "apps"))
        self.paths = [ARCHITECTURES]
        if "architectures" in config:
            extra = self.directory(config["architectures"])
            if extra != ARCHITECTURES:
                self.paths.append(extra)
        self.default = config.get("default_architecture")
        if self.default is not None:
            identifier(self.default)
        self.settings = config.get("settings", {})
        self.hosts = config.get("hosts", {})
        self.legacy_settings = config.get("legacy_settings", {})
        for group in (self.settings, self.hosts, self.legacy_settings):
            if not isinstance(group, dict) or any(not isinstance(item, dict) for item in group.values()):
                raise CatalogError(f"expected grouped settings in {config_file}")

    def directory(self, value: str) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise CatalogError("expected a directory path")
        return (self.root / Path(value).expanduser()).resolve()

    def architectures(self) -> dict[str, Path]:
        result = {}
        for folder in self.paths:
            for path in sorted(folder.glob("*/architecture.json")):
                key = identifier(path.parent.name)
                if key in result:
                    raise CatalogError(f"duplicate architecture: {key}")
                result[key] = path.parent
        return result

    def select(self, user: str | None = None, model: str | None = None, legacy: str | None = None):
        for source, name in (("user", user), ("model", model), ("project", self.default), ("legacy", legacy)):
            if name is not None:
                return identifier(name), source
        installed = self.architectures()
        if len(installed) == 1:
            return next(iter(installed)), "installed"
        raise CatalogError("select an architecture or set default_architecture in .trellis/config.json")

    def summaries(self) -> dict[str, dict[str, Any]]:
        result = {}
        for name, folder in self.architectures().items():
            spec = read_json(resource(folder, "architecture.json"))
            fields = ("title", "summary", "requires", "features", "required_features", "feature_requires", "cost", "limits")
            result[name] = {k: spec[k] for k in fields if k in spec}
            result[name]["version"] = version(spec, name)
        return result

    def applications(self) -> dict[str, Path]:
        result = {}
        for file in sorted(self.apps.glob("*/application.json")):
            name = identifier(read_json(file).get("id"))
            if name in result:
                raise CatalogError(f"duplicate application ID: {name}")
            result[name] = file.parent
        return result
