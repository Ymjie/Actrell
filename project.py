"""Project configuration and local paths."""

from __future__ import annotations

from pathlib import Path

from .kernel import DeclarationError, identifier, names, read_json

ROOT = Path(__file__).resolve().parent.parent


class Project:
    def __init__(self, root: Path = ROOT):
        self.root = root.expanduser().resolve(strict=True)
        self.state = self.root / ".trellis"
        config_file = self.state / "config.json"
        config = read_json(config_file) if config_file.exists() else {}
        if "architectures" in config:
            raise DeclarationError("remove architectures from project configuration: external directories are unsupported")
        schema = config.get("schema_version", 2 if not config else None)
        keys = {"schema_version", "default_architecture", "settings", "hosts"}
        if type(schema) is not int or schema != 2 or config.keys() - keys:
            raise DeclarationError(f"invalid project configuration: {config_file}")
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
