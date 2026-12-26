"""Bound host data, including values introduced by contracts."""

import json

from .errors import InvalidRequest
from .values import plain

TEXT_LIMIT = 1024
DATA_LIMIT = 4096
DEFINITION_LIMIT = 16384


def check_size(field, actual, limit):
    if actual > limit:
        raise InvalidRequest("payload too large", code="payload.too_large", field=field[:160],
                             actual=actual, limit=limit)


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


def check_payload(value, field, *, definition=False):
    defaults = 0

    def visit(item, path):
        nonlocal defaults
        if isinstance(item, str):
            check_size(path, len(item), TEXT_LIMIT)
        elif isinstance(item, dict):
            for key, child in item.items():
                check_size(path + ".<key>", len(key), TEXT_LIMIT)
                location = path + "." + key[:64]
                visit(child, location)
                if definition and key == "default":
                    defaults += size(child)
                    check_size(location, defaults, DATA_LIMIT)
        elif isinstance(item, (list, tuple)):
            for index, child in enumerate(item):
                visit(child, f"{path}[{index}]")

    try:
        value = plain(value)
        visit(value, field)
        check_size(field, size(value), DEFINITION_LIMIT if definition else DATA_LIMIT)
    except InvalidRequest:
        raise
    except (RecursionError, TypeError, ValueError) as error:
        raise InvalidRequest("expected finite JSON data", field=field) from error
