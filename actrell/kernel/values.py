"""The data boundary shared by storage, request parameters and action results."""

import json
import math
from collections.abc import Mapping


def unique_fields(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate JSON field")
    return result


def decode(text):
    return plain(json.loads(text, object_pairs_hook=unique_fields))


def plain(value):
    """Copy nested data into finite JSON values with string keys."""
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise ValueError("expected finite JSON data with string keys")


def canonical(value):
    # Python equality conflates e.g. True, 1 and 1.0. JSON distinguishes them.
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))
