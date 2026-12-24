"""Project configuration and installed architecture declarations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.architectures import ARCHITECTURE_API
from ..core.declarations import CatalogError, identifier, read_json, resource

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parent
ARCHITECTURES = PACKAGE / "architectures"


def architecture_version(config: dict, name: str) -> str:
    api = config.get("architecture_api")
    if type(api) is not int or api != ARCHITECTURE_API:
        raise CatalogError(f"{name}: expected architecture_api {ARCHITECTURE_API}")
    value = config.get("version", "1")
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{name}: invalid version")
    return value


class Project:
    def __init__(self, root: Path = ROOT):
        self.root = root.expanduser().resolve(strict=True)
        self.state = self.root / ".trellis"
        config_file = self.state / "config.json"
        config = read_json(config_file) if config_file.exists() else {}
        schema = config.get("schema_version", 2 if not config else None)
        keys = {"schema_version", "architectures", "default_architecture", "settings", "hosts"}
        if type(schema) is not int or schema != 2 or config.keys() - keys:
            raise CatalogError(f"invalid project configuration: {config_file}")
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
        for group in (self.settings, self.hosts):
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

    def select(self, architecture=None, by=None):
        if architecture:
            return identifier(architecture), by or "model"
        if by:
            raise CatalogError("--by requires --architecture")
        if self.default:
            return self.default, "project"
        installed = self.architectures()
        if len(installed) == 1:
            return next(iter(installed)), "installed"
        raise CatalogError(f"choose --architecture from {sorted(installed)} or set default_architecture")

    def summaries(self) -> dict[str, dict[str, Any]]:
        result = {}
        for name, folder in self.architectures().items():
            spec = read_json(resource(folder, "architecture.json"))
            fields = (
                "title",
                "summary",
                "requires",
                "features",
                "required_features",
                "feature_requires",
                "cost",
                "limits",
            )
            result[name] = {k: spec[k] for k in fields if k in spec}
            result[name]["version"] = architecture_version(spec, name)
        return result
