"""Canonical, immutable and serializable values at the extension boundary."""

import hashlib
import json
import math
from collections.abc import Mapping
from types import MappingProxyType


def nonempty(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonempty string")
    return value.strip()


def distinct(values):
    return list(dict.fromkeys(values))


def signature(payload):
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, (set, frozenset)):
        return frozenset(map(freeze, value))
    if isinstance(value, (list, tuple)):
        return tuple(map(freeze, value))
    return value


def plain(value):
    """Copy a driver result into JSON values, including nested read-only state."""
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    if value is None or isinstance(value, (str, int)) or isinstance(value, float) and math.isfinite(value):
        return value
    raise ValueError("result must be finite JSON with string keys")
