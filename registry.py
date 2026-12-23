"""Resolve only the selected module, task and role. Descriptors contain data, not hooks."""
from __future__ import annotations

import os
import sys
from functools import cached_property
from pathlib import Path
from typing import Any

from . import app_contract
from .architecture import Application, Architecture, identifier
from .catalog import APP_SCHEMA, CatalogError, load_catalogs, read_json, resource
from .operations import record_operation
from .project import names, version


def discover(application: Application) -> list[str]:
    if application.module_ids is not None:
        return list(application.module_ids)
    return sorted(path.parent.name for path in application.modules.glob("*/module.json") if path.is_file())


def _names(values: list[str], available: dict, label: str) -> list[str]:
    if not isinstance(values, list) or not all(isinstance(x, str) for x in values):
        raise CatalogError(f"{label} must be an array of names")
    if len(values) != len(set(values)):
        raise CatalogError(f"duplicate {label}: {values}")
    missing = set(values) - available.keys()
    if missing:
        raise CatalogError(f"unknown {label}: {sorted(missing)}")
    return values


class Module:
    """One business directory. All task and tool names are module-local."""

    def __init__(self, name: str, application: Application):
        self.name = identifier(name)
        self.application = application
        if application.module_ids is not None and name not in application.module_ids:
            raise CatalogError(f"unregistered module: {application.name}:{name}")
        self.root = (application.modules / name).resolve()
        if not self.root.is_relative_to(application.modules.resolve()):
            raise CatalogError(f"module outside the application: {name}")
        if application.schema == APP_SCHEMA and self.root != application.modules.resolve() / name:
            raise CatalogError(f"module must have its own directory: {name}")
        config = read_json(resource(self.root, "module.json"))
        if type(config.get("schema_version")) is not int or config["schema_version"] != application.schema:
            raise CatalogError(f"{name}: module.json schema_version must be {application.schema}")
        unknown = config.keys() - {
            "schema_version", "entry", "roles", "tasks", "catalogs", "policies", "acceptance",
            "materials", "resources", "version", "trellis_api", "summary", "role_templates", "formats",
        }
        if unknown:
            raise CatalogError(f"{name}: unknown module fields: {sorted(unknown)}")
        self.version = version(config, name)
        self.summary = config.get("summary", name)
        self.catalogs = names(config.get("catalogs", []), "catalogs")
        self.policies = application.policies + names(config.get("policies", []), "policies")
        self.acceptance = names(config.get("acceptance", []), "acceptance")
        self.materials = config.get("materials", {})
        if not isinstance(self.materials, dict):
            raise CatalogError("materials must map names to files")
        self.formats = config.get("formats", {})
        if not isinstance(self.formats, dict):
            raise CatalogError("formats must map format IDs to material names")
        for fmt, alias in self.formats.items():
            if identifier(alias) not in self.materials:
                raise CatalogError(f"{name}: unknown material {alias} for {fmt}")
        self.resources = names(config.get("resources", []), "resources")
        self.required_roles = config.get("roles", {})
        self.templates = config.get("role_templates", {})
        self.tasks = config.get("tasks", {})
        if not all(isinstance(group, dict) for group in (self.tasks, self.required_roles, self.templates)):
            raise CatalogError(f"{name}: expected task and role maps")
        if self.required_roles.keys() & self.templates.keys():
            raise CatalogError(f"{name}: duplicate role template")
        if not (self.tasks or self.catalogs or self.materials or self.resources):
            raise CatalogError(f"{name}: empty module")
        for key in (*self.required_roles, *self.templates, *self.templates.values(), *self.tasks):
            identifier(key)
        self.entry = None
        if application.schema == APP_SCHEMA:
            app_contract.check_module(self, config)
            if "entry" in config:
                self.entry = resource(self.root, config["entry"])
                if self.entry != self.root / "entry.md":
                    raise CatalogError(f"{name}: task entry must be a public document")
        elif self.tasks or "entry" in config or (self.root / "SKILL.md").exists():
            self.entry = resource(self.root, config.get("entry", "SKILL.md"))

    def public_file(self, path: str, directory: str) -> Path:
        file = resource(self.root, path)
        if self.application.schema == APP_SCHEMA and not file.is_relative_to(self.root / directory):
            raise CatalogError(f"{self.name}: public files must be under {directory}/")
        return file

    @property
    def architecture(self) -> Architecture:
        return self.application.architecture

    @cached_property
    def roles(self) -> dict[str, str]:
        optional = {key: f"architecture:{target}" for key, target in self.templates.items()
                    if target in self.architecture.roles}
        return {**self.required_roles, **optional}

    def role_file(self, role: str) -> Path:
        value = self.roles.get(role)
        if not isinstance(value, str):
            raise CatalogError(f"{self.name}: missing role definition: {role}")
        if value.startswith("architecture:"):
            return self.architecture.role_file(value.removeprefix("architecture:"))
        return resource(self.root, value)

    def task(self, key: str) -> dict[str, Any]:
        spec = self.tasks.get(key)
        if not isinstance(spec, dict):
            raise CatalogError(f"{self.name}: unknown or invalid task: {key}")
        if not isinstance(spec.get("title"), str) or not spec["title"].strip():
            raise CatalogError(f"{self.name}/{key}: missing task title")
        unknown = spec.keys() - {"title", "guide", "acceptance", "resources", "roles", "catalogs", "tools"}
        if unknown:
            raise CatalogError(f"{self.name}/{key}: unknown task fields: {sorted(unknown)}")
        return spec

    def capabilities(self, key: str) -> dict[str, dict[str, Any]]:
        spec = self.task(key)
        if "catalogs" in spec:
            tools = load_catalogs(self.root, spec["catalogs"])
            catalog = {item["id"]: item for item in tools if item.get("public", True)}
        else:
            catalog = self.published if "tools" in spec else {}
        selected = _names(spec.get("tools", list(catalog)), catalog, "tools")
        return {name: catalog[name] for name in selected}

    @cached_property
    def published(self) -> dict[str, dict[str, Any]]:
        items = load_catalogs(self.root, self.catalogs, schema=self.application.schema)
        if self.application.schema == APP_SCHEMA:
            for item in items:
                app_contract.check_capability(self, item)
        return {item["id"]: item for item in items if item.get("public", True)}

    @cached_property
    def bindings(self) -> dict[str, dict]:
        return app_contract.load_bindings(self)

    def binding_for(self, item: dict) -> dict:
        if self.application.schema == APP_SCHEMA:
            return self.bindings[item["id"]]
        return item

    def guidance(self, item: dict) -> dict:
        guidance = {
            "policies": self.policies + item.get("policies", []),
            "acceptance": self.acceptance + item.get("acceptance", []),
        }
        if self.formats:
            formats = set(item.get("input", {}).values()) | set(item.get("output", {}).values())
            guidance["formats"] = {fmt: alias for fmt, alias in self.formats.items() if not item or fmt in formats}
        return guidance

    def contracts_for(self, item: dict) -> dict:
        """Materialize only the selected capability's public wire formats."""
        if self.application.schema == 1 and self.application.contract_file is None:
            return {}
        result = {}
        for direction in ("input", "output"):
            for port, fmt in item.get(direction, {}).items():
                contract = self.application.contracts.get(fmt)
                label = f"{item['id']}.{direction}.{port} ({fmt})"
                if not isinstance(contract, dict):
                    raise CatalogError(f"{label}: missing format contract")
                for field in ("media_type", "summary"):
                    if not isinstance(contract.get(field), str) or not contract[field].strip():
                        raise CatalogError(f"{label}: declare {field}")
                if "example" not in contract:
                    raise CatalogError(f"{label}: provide an example")
                result[fmt] = {key: contract[key] for key in ("media_type", "summary", "example")}
        return result

    def context(self, key: str, role: str | None = None) -> dict[str, Any]:
        spec = self.task(key)
        roles = _names(spec.get("roles", list(self.roles)), self.roles, "roles")
        context = {
            "schema_version": 1,
            "application": self.application.name,
            "architecture": self.architecture.name,
            "module": self.name,
            "task": key,
            "title": spec["title"],
            "roles": roles,
            "tools": list(self.capabilities(key)),
        }
        if self.entry:
            context["entry"] = str(self.entry)
        for field in ("guide", "acceptance"):
            if field in spec:
                context[field] = str(self.public_file(spec[field], "references"))
        resources = spec.get("resources", [])
        if not isinstance(resources, list):
            raise CatalogError(f"{self.name}/{key}: resources must be an array")
        context["resources"] = [str(self.public_file(path, "assets")) for path in resources]
        if role is not None:
            if role not in roles:
                raise CatalogError(f"{self.name}/{key}: role not registered for task: {role}")
            context.update(role=role, role_file=str(self.role_file(role)), **self.architecture.guides)
        return context

    def check(self, *, strict: bool = False) -> None:
        for name, path in self.materials.items():
            identifier(name)
            file = self.public_file(path, "references")
            if strict and not file.read_text(encoding="utf-8").strip():
                raise CatalogError(f"{self.name}: provide readable content for {name}")
        for path in self.resources:
            self.public_file(path, "assets")
        for item in self.published.values():
            if strict:
                app_contract.check_public_fields(item)
            self.command(item)
            if strict or self.application.contract_file is not None:
                self.contracts_for(item)
            if "legacy_argv" in self.binding_for(item):
                self.command(item, legacy=True)
        if strict and self.formats:
            unknown = self.formats.keys() - self.application.contracts.keys()
            if unknown:
                raise CatalogError(f"{self.name}: missing format contracts: {sorted(unknown)}")
        for role in self.roles:
            self.role_file(role)
        for key in self.tasks:
            self.context(key)
            for item in self.capabilities(key).values():
                self.command(item)

    def command(self, item: dict[str, Any], *, legacy: bool = False) -> list[str]:
        """Only explicitly installed local programs can be entry points."""
        binding = self.binding_for(item)
        argv = binding["legacy_argv"] if legacy and "legacy_argv" in binding else binding["argv"]
        command = []
        for value in argv:
            if value == "{python}":
                command.append(sys.executable)
            elif value.startswith("{root}/"):
                try:
                    path = resource(self.root, value.removeprefix("{root}/"))
                except CatalogError as exc:
                    raise CatalogError(f"{item['id']}: missing or external program resource") from exc
                command.append(str(path))
            else:
                command.append(value)
        program, *args = argv
        if program == "{python}":
            if not args or not args[0].startswith("{root}/"):
                raise CatalogError(f"{item['id']}: expected a module-local Python script")
        elif not program.startswith("{root}/") or not os.access(command[0], os.X_OK):
            raise CatalogError(f"{item['id']}: expected a module-local executable")
        entry = command[1] if program == "{python}" else command[0]
        if self.application.schema == APP_SCHEMA and not Path(entry).is_relative_to(self.root / "scripts"):
            raise CatalogError(f"{item['id']}: bind an entry point under scripts/")
        return command

    def run(self, key: str, tool: str, arguments: list[str], run_dir: Path) -> dict[str, Any]:
        item = self.capabilities(key).get(tool)
        if item is None:
            raise CatalogError(f"{self.name}/{key}: unavailable capability: {tool}")
        versioned = self.application.schema == APP_SCHEMA or item.get("input") or item.get("output")
        if versioned and "legacy_argv" not in self.binding_for(item):
            raise CatalogError("versioned calls need a goal")
        return self.execute(item, arguments, run_dir, task=key)

    def execute(self, item: dict, arguments: list[str], run_dir: Path, *, task: str | None = None,
                operation_id: str | None = None, binding: dict | None = None) -> dict[str, Any]:
        run_dir = run_dir.expanduser().resolve()
        env = dict(
            os.environ, TRELLIS_ROOT=str(self.root), TRELLIS_RUN_DIR=str(run_dir),
            TRELLIS_APP=self.application.name, TRELLIS_ARCHITECTURE=self.architecture.name,
            TRELLIS_MODULE=self.name, TRELLIS_TASK=task or "", PYTHONDONTWRITEBYTECODE="1",
        )
        if binding:
            env.update(TRELLIS_GOAL=binding["goal_id"], TRELLIS_INSTANCE=binding["instance_id"],
                       TRELLIS_ACTOR=binding["actor"], TRELLIS_OPERATION=operation_id)
            for direction in ("input", "output"):
                for port, path in binding[direction].items():
                    key = f"TRELLIS_{direction}_{port}".upper().replace("-", "_")
                    env[key] = path
        return record_operation(
            command=[*self.command(item, legacy=binding is None), *arguments], environment=env,
            capability=item, run_dir=run_dir, cwd=Path.cwd(), module=self.name, task=task,
            operation_id=operation_id, binding=binding,
            timeout_seconds=None, note=None, artifact_values=binding["output"].values() if binding else [],
            application=self.application.name, architecture=self.architecture.name,
        )
