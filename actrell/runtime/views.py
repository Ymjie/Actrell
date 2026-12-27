"""Immutable observation baselines. No user values are kept in the cache."""

from ..catalog.definitions import read_json
from ..kernel.errors import InvalidRequest
from ..kernel.idempotency import signature
from ..storage.atomic import locked, write_json


def remember(directory, key, entry):
    path = directory.with_suffix(".views.json")
    with locked(path.with_suffix(".lock")):
        entries = read_json(path) if path.exists() else {}
        entries.pop(key, None)
        entries[key] = entry
        while len(entries) > 64:
            del entries[next(iter(entries))]
        write_json(path, entries)


def lookup(directory, key):
    if key is None:
        return None
    path = directory.with_suffix(".views.json")
    entry = read_json(path).get(key) if path.exists() else None
    if not entry:
        raise InvalidRequest("视图已过期，请重新读取", code="intelligence.stale", field="view_id",
                             category="revision_conflict")
    return entry


def fingerprints(values):
    return {name: signature("field", value)[:16] for name, value in values.items()}


def project(result, bindings, previous, *, partial=False, sources=None):
    cards = result["actions"]
    observation = result.get("observation", {})
    current = {"revision": result["revision"], "bindings": bindings, "partial": partial,
               "actions": fingerprints(cards), "observation": fingerprints(observation),
               "gaps": signature("gaps", result.get("gaps", []))[:16]}
    if sources:
        fields, intelligence, raw, gaps = sources
        for name, card in cards.items():
            if "ref" in card or "context_ref" in card:
                current["actions"][name] = signature("action", [card, fields[name], intelligence.get(name)])[:16]
        if observation == {"ref": "observation"}:
            current["observation"]["ref"] = signature("observation", raw)[:16]
        current["gaps"] = signature("gaps", gaps)[:16]
    digest = signature(result["instance_id"], current)
    result["view_id"] = f"v{result['revision']}-{digest[:8]}"
    if not previous or previous["partial"]:
        return current
    result["mode"] = "delta"
    for key in ("actions", "observation"):
        before, after = previous[key], current[key]
        changed = {k: result[key][k] for k, v in after.items() if before.get(k) != v}
        removed = sorted(before.keys() - after.keys())
        if changed:
            result[key] = changed
        else:
            result.pop(key, None)
        if removed:
            result["removed_" + key] = removed
    if current["gaps"] == previous["gaps"]:
        result.pop("gaps", None)
    else:
        result.setdefault("gaps", [])
    return current
