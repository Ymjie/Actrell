"""Validate and query capability descriptions. Reading a catalog never runs a tool."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = 1
APP_SCHEMA = 2
CAPABILITY_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LOCAL_EFFECTS = frozenset({"offline", "local-files"})
NETWORK_EFFECTS = frozenset({"network-read", "network-active", "network-probe"})
PUBLIC_EFFECTS = LOCAL_EFFECTS | NETWORK_EFFECTS
PUBLIC_FIELDS = ("title", "summary", "questions", "input", "output", "effect", "limits",
                 "features", "requires", "parameters", "version", "default_timeout_seconds",
                 "id", "policies", "acceptance")
REQUIRED_FIELDS = {
    "id",
    "title",
    "summary",
    "questions",
    "limits",
    "effect",
    "default_timeout_seconds",
}


class CatalogError(ValueError):
    pass


def _unique_fields(items: list[tuple[str, Any]]) -> dict[str, Any]:
    data = {}
    for key, value in items:
        if key in data:
            raise CatalogError(f"duplicate JSON field: {key}")
        data[key] = value
    return data


def parse_object(text: str) -> dict[str, Any]:
    document = json.loads(text, object_pairs_hook=_unique_fields)
    if not isinstance(document, dict):
        raise CatalogError("expected a JSON object")
    return document


def read_json(path: Path) -> dict[str, Any]:
    try:
        return parse_object(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CatalogError(f"cannot read {path}: {exc}") from exc


def resource(root: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise CatalogError(f"expected a relative resource path: {name!r}")
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise CatalogError(f"missing or external resource: {name}")
    return path


def load_catalogs(
    root: Path, paths: list[str], *, effects: Iterable[str] = PUBLIC_EFFECTS, schema: int = SCHEMA_VERSION,
) -> list[dict[str, Any]]:
    if not isinstance(paths, list):
        raise CatalogError("catalogs must be an array of relative file paths")
    capabilities = {}
    for name in paths:
        document = read_json(resource(root, name))
        for tool in validate_catalog(document, effects=effects, schema=schema):
            if tool["id"] in capabilities:
                raise CatalogError(f"{name}: duplicate capability id: {tool['id']}")
            capabilities[tool["id"]] = tool
    return list(capabilities.values())


def validate_binding(key: str, binding: dict) -> None:
    if not isinstance(binding, dict) or "argv" not in binding:
        raise CatalogError(f"{key}: missing argv")
    for field in ("argv", "legacy_argv"):
        if field in binding:
            argv = binding[field]
            if not isinstance(argv, list) or not argv or any(
                not isinstance(arg, str) or not arg or "\x00" in arg for arg in argv
            ):
                raise CatalogError(f"{key} {field} must be non-empty strings")


def validate_catalog(
    document: dict[str, Any], *, effects: Iterable[str] = PUBLIC_EFFECTS, schema: int = SCHEMA_VERSION,
) -> list[dict[str, Any]]:
    if (
        not isinstance(document, dict)
        or type(document.get("schema_version")) is not int
        or document["schema_version"] != schema
    ):
        raise CatalogError(f"catalog schema_version must be {schema}")
    if schema == APP_SCHEMA and document.keys() - {"schema_version", "capabilities"}:
        raise CatalogError("unexpected public catalog fields")
    raw_items = document.get("capabilities")
    if not isinstance(raw_items, list) or not raw_items:
        raise CatalogError("catalog capabilities must be a non-empty list")
    seen: set[str] = set()
    validated: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise CatalogError(f"capability #{index + 1} must be an object")
        missing = sorted(REQUIRED_FIELDS - set(raw))
        if missing:
            raise CatalogError(
                f"capability #{index + 1} is missing fields: {', '.join(missing)}"
            )
        capability_id = raw["id"]
        if not isinstance(capability_id, str) or not CAPABILITY_ID_RE.fullmatch(capability_id):
            raise CatalogError(f"invalid capability id: {capability_id!r}")
        if capability_id in seen:
            raise CatalogError(f"duplicate capability id: {capability_id}")
        seen.add(capability_id)
        if "version" in raw and (not isinstance(raw["version"], str) or not raw["version"].strip()):
            raise CatalogError(f"{capability_id}: expected version string")
        if type(raw.get("public", True)) is not bool:
            raise CatalogError(f"{capability_id}: public must be a boolean")
        parameters = raw.get("parameters", {})
        if not isinstance(parameters, dict):
            raise CatalogError(f"{capability_id}: parameters must be a map")
        for name, spec in parameters.items():
            if not CAPABILITY_ID_RE.fullmatch(name) or not isinstance(spec, dict):
                raise CatalogError(f"{capability_id}: invalid parameter {name}")
            if spec.keys() - {"summary", "required", "example"} or type(spec.get("required", False)) is not bool:
                raise CatalogError(f"{capability_id}: invalid parameter declaration {name}")
            if any(not isinstance(spec.get(k), str) or not spec[k].strip() for k in ("summary", "example")):
                raise CatalogError(f"{capability_id}.{name}: provide a parameter summary and example")
        for name in ("requires", "features", "policies", "acceptance"):
            values = raw.get(name, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
                raise CatalogError(f"{capability_id}: expected a string list for {name}")
        for direction in ("input", "output"):
            ports = raw.get(direction, {})
            if not isinstance(ports, dict) or any(
                not CAPABILITY_ID_RE.fullmatch(port) or not isinstance(fmt, str) or not fmt.strip()
                for port, fmt in ports.items()
            ):
                raise CatalogError(f"{capability_id}: invalid {direction} formats")
        for field in ("title", "summary", "limits"):
            if not isinstance(raw[field], str) or not raw[field].strip():
                raise CatalogError(f"capability {capability_id} needs non-empty {field}")
        if not isinstance(raw["effect"], str) or raw["effect"] not in effects:
            raise CatalogError(
                f"capability {capability_id} has invalid effect: {raw['effect']!r}"
            )
        questions = raw["questions"]
        if (
            not isinstance(questions, list)
            or not questions
            or any(not isinstance(item, str) or not item.strip() for item in questions)
        ):
            raise CatalogError(f"capability {capability_id} questions must be non-empty strings")
        if schema == APP_SCHEMA:
            if raw.keys() & {"argv", "legacy_argv"} or not raw.get("public", True):
                raise CatalogError(f"{capability_id}: publish only public contracts, put commands in bindings.json")
        else:
            validate_binding(capability_id, raw)
        timeout = raw["default_timeout_seconds"]
        if (
            not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
            or timeout <= 0 or not math.isfinite(timeout)
        ):
            raise CatalogError(f"capability {capability_id} has invalid default timeout")
        validated.append(raw)
    return validated


def search_capabilities(
    capabilities: Iterable[dict[str, Any]], query: str | None = None
) -> list[dict[str, Any]]:
    items = list(capabilities)
    if not query or not query.strip():
        return items
    terms = [term.casefold() for term in query.split() if term.strip()]
    matches: list[dict[str, Any]] = []
    for item in items:
        text = "\n".join(
            [
                str(item["id"]),
                str(item["title"]),
                str(item["summary"]),
                str(item["limits"]),
                *[str(value) for value in item["questions"]],
            ]
        ).casefold()
        if all(term in text for term in terms):
            matches.append(item)
    return matches
