"""Immutable observation baselines. No user values are kept in the cache."""

import base64
import re
import secrets

from ..kernel.errors import InvalidRequest
from ..catalog.definitions import read_json
from ..interaction import size
from ..kernel.idempotency import signature
from ..storage.atomic import locked, write_json


def locate(root, view_id):
    if (not isinstance(view_id, str) or not re.fullmatch(r"[it][A-Za-z0-9_-]{40}[0-9a-f]{10}", view_id)
            or signature("route", [str(root), view_id[:-10]])[:10] != view_id[-10:]):
        raise InvalidRequest("请从当前项目的回执复制完整视图号", field="view_id", code="view.invalid")
    return view_id[0] + "-" + base64.urlsafe_b64decode(view_id[1:-10])[:16].hex()


def publish(root, directory, result, entry):
    """Encode the storage route, a unique attempt and a project mismatch check."""
    instance_id = result["instance_id"]
    payload = bytes.fromhex(instance_id[2:]) + secrets.token_bytes(14)
    route = instance_id[0] + base64.urlsafe_b64encode(payload).decode("ascii")
    key = route + signature("route", [str(root), route])[:10]
    remember(directory, key, entry)
    result["view_id"] = key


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
    return read_json(path).get(key) if path.exists() else None


def repeated_issue(directory, key, problem, submission):
    """Keep only fingerprints of the last failed correction in this view's bounded cache."""
    path = directory.with_suffix(".views.json")
    with locked(path.with_suffix(".lock")):
        entries = read_json(path) if path.exists() else {}
        if key not in entries:
            return False
        entry = entries[key]
        previous = entry.get("repair", {})
        if previous.get("submission") == submission and previous.get("problem") == problem:
            return previous["repeated"]
        repeated = previous.get("problem") == problem
        entry["repair"] = {"problem": problem, "submission": submission, "repeated": repeated}
        write_json(path, entries)
        return repeated


def fingerprints(values):
    return {name: signature("field", value)[:16] for name, value in values.items()}


def project(result, bindings, previous, *, routes, access, fields, partial=False, sources=None):
    observation = result.get("observation", {})
    current = {"revision": result["revision"], "bindings": bindings, "partial": partial,
               "phase": result.get("phase"), "fields": fingerprints(fields), "observation": fingerprints(observation),
               "gaps": signature("gaps", result.get("gaps", []))[:16]}
    current["routes"] = routes
    if access:
        current["actor"] = access.actor
        current["source"] = access.source
        tasks = access.doc.get("tasks", {})
        current["tasks"] = {key: signature("task", tasks[key]) for _, key in routes.values() if key}
    if sources:
        raw, gaps = sources
        if "observation_ref" in result:
            current["observation_ref"] = signature("observation", raw)[:16]
        current["gaps"] = signature("gaps", gaps)[:16]
    if not previous or previous["partial"]:
        return current
    result["mode"] = "delta"
    # A complete baseline has already supplied this exact form. A fresh read,
    # a different task/phase or a changed contract always gets the full shape.
    for label, card in result["actions"].items():
        if (size(card.get("fields")) > 320 and current["phase"] == previous["phase"]
                and current["routes"][label] == previous["routes"].get(label)
                and current.get("tasks") == previous.get("tasks")
                and current["fields"][label] == previous["fields"].get(label)):
            card["same_fields"] = list(card.pop("fields"))
            card["ref"] = "action/" + label
    if current.get("observation_ref") == previous.get("observation_ref"):
        result.pop("observation_ref", None)
    removed = sorted(previous["observation"].keys() - current["observation"].keys())
    if removed:
        result["removed_observation"] = removed
    if observation:
        changed = {k: observation[k] for k, v in current["observation"].items()
                   if previous["observation"].get(k) != v}
        if changed:
            result["observation"] = changed
        else:
            result.pop("observation")
    if current["gaps"] == previous["gaps"]:
        result.pop("gaps", None)
    else:
        result.setdefault("gaps", [])
    return current


def recent_changes(doc, since):
    """Show the tail of a real revision interval, with a route to the full events."""
    end = doc["revision"]
    items = {}
    for revision in range(max(since + 1, end - 2, 2), end + 1):
        event = doc["events"][str(revision)]
        row = {"action": event["action"][:100]}
        for key in ("ref", "version", "from", "to", "values", "result"):
            if key == "result" and "task_id" in event and event["action"].startswith("@"):
                continue
            if key in event and size(event[key]) <= 240 - size(row):
                row[key] = event[key]
        items[str(revision)] = row
    return {"ref": "events", "since": since, "total": end - max(since, 1), "recent": items}
