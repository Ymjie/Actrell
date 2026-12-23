"""Structured invocation over the same named file ports and parameters as the CLI."""
from __future__ import annotations

from mimetypes import guess_extension

from .catalog import CatalogError, parse_object
from .project import identifier


REQUEST_FIELDS = ("input", "output", "parameters")


def request_schema(item: dict, contracts: dict) -> dict:
    """Derive a closed JSON Schema and a complete example from one public capability."""
    groups = {}
    example = {}
    for group in REQUEST_FIELDS:
        fields = {}
        required = []
        values = {}
        for name, spec in item.get(group, {}).items():
            field = {"type": "string", "minLength": 1}
            if group == "parameters":
                field["description"] = spec["summary"]
                values[name] = spec["example"]
                if spec.get("required"):
                    required.append(name)
            else:
                required.append(name)
                if group == "input":
                    field["description"] = f"{spec} · 已登记的产物版本引用"
                    field["pattern"] = "^[a-z0-9]+(-[a-z0-9]+)*@[1-9][0-9]*$"
                    values[name] = f"source-{name}@1"
                else:
                    field["description"] = f"{spec} · 工作区内新文件，格式为 [产物名=]文件名"
                    suffix = guess_extension(contracts[spec]["media_type"], strict=False) or ""
                    values[name] = name + suffix
            fields[name] = field
        groups[group] = {"type": "object", "properties": fields, "required": required, "additionalProperties": False}
        if values:
            example[group] = values
    return {"type": "object", "properties": groups, "additionalProperties": False,
            "required": [key for key in groups if groups[key]["required"]], "examples": [example]}


def request_options(raw: str) -> tuple[list[str], list[str], list[str]]:
    """Decode JSON without losing duplicate names or interpreting values as options."""
    request = parse_object(raw)
    unknown = request.keys() - set(REQUEST_FIELDS)
    if unknown:
        raise CatalogError(f"unknown request fields: {sorted(unknown)}")

    def options(group: str) -> list[str]:
        values = request.get(group, {})
        if not isinstance(values, dict):
            raise CatalogError(f"{group}: expected a name-to-string object")
        result = []
        for name, value in sorted(values.items()):
            if not isinstance(value, str) or not value:
                raise CatalogError(f"{group}.{name}: expected a nonempty string")
            result.append(f"{identifier(name)}={value}")
        return result

    return options("input"), options("output"), options("parameters")
