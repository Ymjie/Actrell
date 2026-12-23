"""Reserve, copy and sign a new directory of verified goal artifacts."""

from __future__ import annotations

import ctypes
import fcntl
import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4

from .artifacts import overlaps
from .declarations import identifier
from .state import nonempty
from .storage import fingerprint, sync_directory


def folder_id(path):
    if path.resolve() != path or not path.is_dir():
        return None
    stat = path.stat()
    return [stat.st_dev, stat.st_ino]


def publish_directory(source, target):
    """Use the platform's exclusive directory rename when available."""
    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(source), os.fsencode(target)
    if sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        code = libc.renamex_np(src, dst, 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        code = libc.renameat2(-100, src, -100, dst, 1)  # AT_FDCWD, RENAME_NOREPLACE
    else:
        # Serialize cooperative publishers on other POSIX hosts.
        fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            if os.path.lexists(target):
                raise FileExistsError(f"delivery conflict: {target}")
            source.rename(target)
        finally:
            os.close(fd)
        return
    if code:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(target))


def manifest(goal, refs):
    entries = {}
    paths = []
    for value in refs:
        ref, sep, name = value.partition("=")
        item = goal.artifacts.require(ref)
        path = Path(name if sep else Path(item["path"]).name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("use REF or REF=relative/path for each delivery file")
        canonical = Path(str(path).casefold())
        if ref in entries or any(overlaps(canonical, other) for other in paths):
            raise ValueError(f"duplicate or overlapping delivery path: {value}")
        paths.append(canonical)
        entries[ref] = {"path": str(path), "digest": item["digest"], "actor": item["actor"]}
    return entries


def verify(goal, receipt):
    target = Path(receipt["directory"])
    root = Path(goal.data["delivery_dir"])
    expected_target = root / receipt["batch"] if receipt.get("batch") else root
    if target != expected_target or folder_id(target) != receipt["folder_id"]:
        return [f"delivery directory changed: {target}"]
    expected = {e["path"] for e in receipt["files"].values()}
    gaps = [
        f"unexpected delivery file: {path}"
        for path in target.rglob("*")
        if path.is_symlink() or (not path.is_dir() and str(path.relative_to(target)) not in expected)
    ]
    for ref, item in receipt["files"].items():
        try:
            if goal.artifacts.files.digest(target / item["path"]) != item["digest"]:
                gaps.append(f"delivery content changed: {ref}")
        except (OSError, ValueError, RuntimeError):
            gaps.append(f"missing or invalid delivery file: {ref}")
    return gaps


def reserve(goal, args):
    key = nonempty(args.request_id)
    data = goal.data
    if goal.assignment or not data["delivery_dir"]:
        raise ValueError("main session and activate --delivery-dir are required")
    batch = identifier(args.batch_dir) if args.batch_dir is not None else None
    payload = {"refs": args.ref, "batch": batch} if batch else args.ref
    previous = goal.replay(key, "deliver", payload)
    if previous:
        receipt = data["deliveries"][key]
        if receipt["status"] == "pending":
            return None
        gaps = verify(goal, receipt) if receipt["status"] == "signed" else [receipt["reason"]]
        if goal.artifacts.stale(receipt["files"]):
            gaps.append("delivery sources are stale")
        if data["status"] != "complete":
            gaps.extend(goal.content_gaps(list(receipt["files"]), batch=bool(batch)))
        return goal.response(receipt=receipt, reused=True, ready=not gaps, gaps=gaps)
    entries = manifest(goal, args.ref)
    goal.authorize("deliver", deliver=list(entries))
    gaps = goal.content_gaps(list(entries), batch=bool(batch))
    if gaps:
        return goal.response(ready=False, gaps=gaps)
    root = Path(data["delivery_dir"])
    target = root / batch if batch else root
    with goal.store.locked(goal):
        if target.resolve() != target or os.path.lexists(target) or any(
            overlaps(target, Path(item["directory"])) and item["status"] == "pending"
            for item in data["deliveries"].values()
        ):
            raise ValueError(f"delivery conflict: {target}")
        if batch:
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
            if root.resolve() != root:
                raise ValueError(f"delivery conflict: {root}")
        folder = target.parent / (".trellis-delivery-" + uuid4().hex)
        folder.mkdir(parents=True, mode=0o700)
        receipt = {
            "request_id": key,
            "directory": str(target),
            "files": entries,
            "status": "pending",
            "temporary": str(folder),
            "folder_id": folder_id(folder),
            "stage": goal.stage["id"],
        }
        if batch:
            receipt["batch"] = batch
        data["deliveries"][key] = receipt
        goal.changed("delivery-reserved", request_id=key)
        goal.remember(key, "deliver", payload, {"request_id": key})
        goal.store.write(goal)
    return None


def copy_files(goal, receipt):
    folder = Path(receipt["temporary"])
    if folder_id(folder) != receipt["folder_id"]:
        raise ValueError("delivery staging directory is missing or has changed")
    # Keep partial bytes in a request-owned scratch file. A crash can leave this one file behind.
    temporary = folder / (folder.name + ".partial")
    temporary.unlink(missing_ok=True)
    for ref, item in receipt["files"].items():
        path = folder / item["path"]
        if path.resolve() != path:
            raise ValueError(f"delivery path changed: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if fingerprint(path) == item["digest"]:
                continue
            raise ValueError(f"staged file conflict: {path}")
        source = Path(goal.artifacts.items[ref]["path"])
        try:
            with source.open("rb") as stream, temporary.open("xb") as out:
                shutil.copyfileobj(stream, out)
                out.flush()
                os.fsync(out.fileno())
            if fingerprint(temporary) != item["digest"]:
                raise ValueError(f"source changed during delivery: {ref}")
            os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        sync_directory(path.parent)
    expected = {e["path"] for e in receipt["files"].values()}
    for path in folder.rglob("*"):
        if path.is_symlink() or (not path.is_dir() and str(path.relative_to(folder)) not in expected):
            raise ValueError(f"unexpected staging file: {path}")


def discard_staging(receipt):
    staging = Path(receipt["temporary"])
    if not os.path.lexists(staging):
        return True
    if folder_id(staging) != receipt["folder_id"]:
        return False
    shutil.rmtree(staging)
    return True


def cancel_pending(receipt):
    target = Path(receipt["directory"])
    discarded = discard_staging(receipt)
    if os.path.lexists(target):
        receipt.update(status="conflict", reason=f"delivery target exists after cancellation: {target}")
    elif not discarded:
        receipt.update(status="conflict", reason=f"delivery staging changed after cancellation: {receipt['temporary']}")
    else:
        receipt.update(status="cancelled", reason="goal cancelled before publication")


def recover(store, key):
    # Only the copier is serialized here. Other goal commands still make progress.
    with (store.directory / "delivery.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        goal = store.load()
        if goal.assignment:
            raise ValueError("main session required")
        receipt = goal.data["deliveries"][key]
        if receipt["status"] != "pending":
            signed = receipt["status"] == "signed"
            return goal.response(receipt=receipt, reused=True, ready=signed, gaps=[] if signed else [receipt["reason"]])
        if goal.data["status"] == "cancelling":
            goal.authorize("resume")
            cancel_pending(receipt)
            goal.changed("delivery-" + receipt["status"], request_id=key)
            store.commit(goal)
            return goal.response(receipt=receipt, ready=False, gaps=[receipt["reason"]])
        target = Path(receipt["directory"])
        gaps = goal.content_gaps(list(receipt["files"]), pending=key, batch=bool(receipt.get("batch")))
        if goal.data["status"] in ("blocked", "active"):
            if goal.data["status"] == "blocked" or goal.diagnostics()["issues"]:
                return goal.response(ready=False, gaps=gaps)
            goal.authorize("deliver", deliver=list(receipt["files"]))
        try:
            if not gaps and not os.path.lexists(target):
                copy_files(goal, receipt)
                with store.locked(goal):
                    if target.resolve() != target:
                        raise ValueError(f"delivery path changed: {target}")
                    publish_directory(Path(receipt["temporary"]), target)
                    sync_directory(target.parent)
            if not gaps:
                gaps = verify(goal, receipt)
        except (FileExistsError, ValueError) as error:
            gaps = [str(error)]
        if gaps:
            discard_staging(receipt)
            receipt.update(status="conflict", reason="; ".join(gaps))
        else:
            receipt.update(status="signed", revision=goal.base_revision + 1)
        goal.changed("delivery-" + receipt["status"], request_id=key)
        store.commit(goal)
        return goal.response(receipt=receipt, ready=not gaps, gaps=gaps)
