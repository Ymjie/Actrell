"""Strict JSON, identifiers and contained paths."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

IDENTIFIER_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class DeclarationError(ValueError):
    pass


def _unique_fields(items: list[tuple[str, Any]]) -> dict[str, Any]:
    data = {}
    for key, value in items:
        if key in data:
            raise DeclarationError(f"duplicate JSON field: {key}")
        data[key] = value
    return data


def parse_json(text: str) -> Any:
    def invalid_constant(value):
        raise DeclarationError(f"invalid JSON constant: {value}")

    return json.loads(text, object_pairs_hook=_unique_fields, parse_constant=invalid_constant)


def parse_object(text: str) -> dict[str, Any]:
    document = parse_json(text)
    if not isinstance(document, dict):
        raise DeclarationError("expected a JSON object")
    return document


def read_json(path: Path) -> dict[str, Any]:
    try:
        return parse_object(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DeclarationError(f"cannot read {path}: {exc}") from exc


def resource(root: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise DeclarationError(f"expected a relative resource path: {name!r}")
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise DeclarationError(f"missing or external resource: {name}")
    return path


def identifier(value: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER_RE.fullmatch(value):
        raise DeclarationError(f"invalid identifier: {value!r}")
    return value


def names(values, label: str) -> list[str]:
    if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip() for x in values):
        raise DeclarationError(f"{label} must be a list of non-empty strings")
    return values
