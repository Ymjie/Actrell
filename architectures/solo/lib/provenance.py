"""Atomic version registration and replay against the original file digests."""

from pathlib import Path

from ....kernel.declarations import names
from ....kernel.errors import (
    InvalidRequest,
    InvalidState,
    PermissionDenied,
    RequestConflict,
)
from ....kernel.values import nonempty
from .artifacts import artifact_name
from ....kernel.batch import row_errors


def normalize(work_item, command, row):
    original = command == "add-input"
    path = nonempty(row.get("path"))
    if original:
        path = str(Path(path).expanduser().resolve())
    else:
        root, resolved = work_item.artifacts.output_location(path)
        path = str(resolved.relative_to(root))
    return {
        "name": nonempty(row.get("name")),
        "fmt": nonempty(row.get("format")),
        "raw": path,
        "sources": names(row.get("sources", []), "sources"),
        "original": original,
    }


def replay(work_item, call, result):
    action, request_id = call.action, call.request_id
    items = result.get("results") or [result["artifact"]]
    for item in items:
        try:
            digest = work_item.artifacts.files.digest(Path(item["path"]))
        except (ValueError, OSError) as error:
            raise RequestConflict(request_id, "file", action=action) from error
        if digest != item["digest"]:
            raise RequestConflict(request_id, "file", action=action)
    result["valid"] = not work_item.artifacts.stale([item["ref"] for item in items])
    return result


def check_sources(artifacts, name, sources):
    pending = set(sources)
    visited = set()
    while pending:
        ref = pending.pop()
        visited.add(ref)
        item = artifacts.items[ref]
        if item["name"] == name:
            raise ValueError(f"{name} would invalidate its own source, choose a distinct output name")
        pending.update(set(item["sources"]) - visited)


def original_path(work, name, raw, sources):
    if name in work.state["expected"]:
        raise ValueError(f"{name} is reserved for a published deliverable, choose a distinct input name")
    if sources:
        raise ValueError("an original input has no sources")
    path = Path(raw).expanduser().resolve(strict=True)
    if path.is_relative_to(work.host.project.state):
        raise PermissionDenied("reserved state directory")
    if any(item["path"] == str(path) and item["name"] != name for item in work.artifacts.items.values()):
        raise ValueError("path belongs to another artifact")
    return path


def register_version(work_item, name, fmt, raw, sources, *, original):
    artifact_name(name)
    artifacts = work_item.artifacts
    actor = work_item.actor.id
    previous = artifacts.latest.get(name)
    if artifacts.by_name.get(name.casefold(), name) != name:
        raise ValueError(f"case collision for {name}")
    if original:
        path = original_path(work_item, name, raw, sources)
    else:
        path = artifacts.output_path(raw)
    if previous:
        old = artifacts.items[previous]
        if old["original"] != original:
            raise PermissionDenied(f"cannot switch between input and output: {name}")
        if original and old["path"] == str(path) and old["format"] == fmt and not artifacts.stale([previous]):
            return old
    for source in sources:
        artifacts.require(source)
    sources = list(dict.fromkeys(sources))
    check_sources(artifacts, name, sources)
    version = int(previous.split("@")[1]) + 1 if previous else 1
    ref = f"{name}@{version}"
    item = {
        "ref": ref, "name": name, "format": fmt, "path": str(path), "digest": artifacts.files.digest(path),
        "sources": sources, "actor": actor,
        "original": original, "previous": previous,
        "revision": work_item.base_revision + 1,
    }
    artifacts.items[ref] = item
    artifacts.latest[name] = ref
    artifacts.by_name[name.casefold()] = name
    return item


def register(work_item, call):
    args = call.params
    action = call.action
    result = []
    used = set()
    for index, row in enumerate(args["rows"]):
        with row_errors(action, index):
            if row["name"] in used:
                raise InvalidRequest("duplicate name", action=action, index=index, field="name")
            used.add(row["name"])
            item = register_version(work_item, **row)
            if item["revision"] == work_item.base_revision + 1:
                work_item.changed(action, ref=item["ref"], previous=item["previous"], sources=item["sources"])
            result.append(item)
    for index, item in enumerate(result):
        if work_item.artifacts.stale([item["ref"]]):
            raise InvalidState(f"sources now stale for {item['ref']}", action=action, index=index, ref=item["ref"])
    payload = {"results": result} if args["batch"] else {"artifact": result[0]}
    return work_item.response(**payload, reused=False)
