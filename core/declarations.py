"""Strict JSON, identifiers and contained paths."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

API_VERSION = 3
IDENTIFIER_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class CatalogError(ValueError):
    pass


def _unique_fields(items: list[tuple[str, Any]]) -> dict[str, Any]:
    data = {}
    for key, value in items:
        if key in data:
            raise CatalogError(f"duplicate JSON field: {key}")
        data[key] = value
    return data


def parse_json(text: str) -> Any:
    return json.loads(text, object_pairs_hook=_unique_fields)


def parse_object(text: str) -> dict[str, Any]:
    document = parse_json(text)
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


def identifier(value: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER_RE.fullmatch(value):
        raise CatalogError(f"invalid identifier: {value!r}")
    return value


def names(values, label: str) -> list[str]:
    if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip() for x in values):
        raise CatalogError(f"{label} must be a list of non-empty strings")
    return values


def version(config: dict, label: str) -> str:
    api = config.get("trellis_api")
    if type(api) is not int or api not in (2, API_VERSION):
        raise CatalogError(f"{label}: incompatible Trellis API: {api}")
    value = config.get("version", "1")
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{label}: invalid version")
    return value
