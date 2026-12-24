"""Project configuration and installed architecture declarations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..capabilities import declared_uses
from ..capabilities.architectures import ARCHITECTURE_API
from ..kernel import DeclarationError, identifier, names, read_json, resource

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parent
ARCHITECTURES = PACKAGE / "architectures"


def architecture_version(config: dict, name: str) -> str:
    api = config.get("architecture_api")
    if type(api) is not int or api != ARCHITECTURE_API:
        raise DeclarationError(f"{name}: found architecture_api {api!r}, expected architecture_api {ARCHITECTURE_API}")
    value = config.get("version", "1")
    if not isinstance(value, str) or not value.strip():
        raise DeclarationError(f"{name}: invalid version")
    return value


def missing_features(spec, host, required=()):
    needed = set(spec.get("requires", ()))
    for feature in (*spec.get("required_features", ()), *required):
        needed.update(spec.get("feature_requires", {}).get(feature, ()))
    return needed - host.allowed


class Project:
    def __init__(self, root: Path = ROOT):
        self.root = root.expanduser().resolve(strict=True)
        self.state = self.root / ".trellis"
        config_file = self.state / "config.json"
        config = read_json(config_file) if config_file.exists() else {}
        schema = config.get("schema_version", 2 if not config else None)
        keys = {"schema_version", "architectures", "default_architecture", "settings", "hosts"}
        if type(schema) is not int or schema != 2 or config.keys() - keys:
            raise DeclarationError(f"invalid project configuration: {config_file}")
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
                raise DeclarationError(f"expected grouped settings in {config_file}")

    def allowed_features(self, host, supported):
        configured = self.hosts.get(host, {}).get("available")
        if configured is None:
            return set(supported)
        return set(supported).intersection(names(configured, "available"))

    def directory(self, value: str) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise DeclarationError("expected a directory path")
        return (self.root / Path(value).expanduser()).resolve()

    def architectures(self) -> dict[str, Path]:
        result = {}
        for folder in self.paths:
            for path in sorted(folder.glob("*/architecture.json")):
                key = identifier(path.parent.name)
                if key in result:
                    raise DeclarationError(f"duplicate architecture: {key}")
                result[key] = path.parent
        return result

    def select(self, architecture=None, by=None, *, host, required, required_uses=()):
        if architecture:
            return identifier(architecture), by or "model"
        if by:
            raise DeclarationError("by requires architecture")
        installed = {
            name: spec for name, spec in self.summaries().items()
            if set(required_uses).issubset(spec["uses"]) and set(required).issubset(spec.get("features", ()))
            and not missing_features(spec, host, required)
        }
        if self.default in installed:
            return self.default, "project"
        if len(installed) == 1:
            return next(iter(installed)), "installed"
        if not installed:
            raise DeclarationError(f"no available architecture_api {ARCHITECTURE_API} architecture for this host, "
                               f"requirements and uses {sorted(required_uses)}")
        raise DeclarationError(f"choose architecture from {sorted(installed)} or set default_architecture")

    def summaries(self, *, include_incompatible=False) -> dict[str, dict[str, Any]]:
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
            api = spec.get("architecture_api")
            compatible = type(api) is int and api == ARCHITECTURE_API
            if not compatible and not include_incompatible:
                continue
            result[name] = {k: spec[k] for k in fields if k in spec}
            if compatible:
                result[name]["uses"] = declared_uses(spec, name)
            result[name].update(
                architecture_api=api, compatible=compatible,
                version=architecture_version(spec, name) if compatible else spec.get("version"),
            )
        return result
