"""Reserve, copy and sign a new directory of verified work item artifacts."""

from __future__ import annotations

from contextlib import contextmanager

import ctypes
import fcntl
import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4

from ..evidence import acceptance
from ...kernel.access import authorize
from ...kernel.policy import observe
from ..architectures import Selection
from ..provenance.artifacts import overlaps
from ...kernel.declarations import identifier
from ...kernel.storage import fingerprint, sync_directory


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


def manifest(work_item, refs):
    entries = {}
    paths = []
    for value in refs:
        ref, sep, name = value.partition("=")
        item = work_item.artifacts.require(ref)
        path = Path(name if sep else Path(item["path"]).name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("use REF or REF=relative/path for each delivery file")
        canonical = Path(str(path).casefold())
        if ref in entries or any(overlaps(canonical, other) for other in paths):
            raise ValueError(f"duplicate or overlapping delivery path: {value}")
        paths.append(canonical)
        entries[ref] = {"path": str(path), "digest": item["digest"], "actor": item["actor"]}
    return entries


def verify(work_item, receipt):
    target = Path(receipt["directory"])
    root = Path(work_item.ext("delivery")["delivery_dir"])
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
            if work_item.artifacts.files.digest(target / item["path"]) != item["digest"]:
                gaps.append(f"delivery content changed: {ref}")
        except (OSError, ValueError, RuntimeError):
            gaps.append(f"missing or invalid delivery file: {ref}")
    return gaps


def replay(work_item, key):
    receipt = work_item.ext("delivery")["deliveries"][key]
    if receipt["status"] == "pending":
        return recover(work_item.store, key)
    gaps = verify(work_item, receipt) if receipt["status"] == "signed" else [receipt["reason"]]
    if work_item.artifacts.stale(receipt["files"]):
        gaps.append("delivery sources are stale")
    return work_item.response(receipt=receipt, reused=True, ready=not gaps, gaps=gaps)


def reserve(work_item, call):
    args = call.params
    key = call.request_id
    batch = identifier(args["batch_dir"]) if args["batch_dir"] is not None else None
    entries = manifest(work_item, args["ref"])
    decision = acceptance.evaluate(work_item, Selection("delivery", tuple(entries)))
    if not decision["ready"]:
        return work_item.response(**decision)
    root = Path(work_item.ext("delivery")["delivery_dir"])
    target = root / batch if batch else root
    if target.resolve() != target or os.path.lexists(target) or any(
        overlaps(target, Path(item["directory"])) and item["status"] == "pending"
        for item in work_item.ext("delivery")["deliveries"].values()
    ):
        # Another process may already have signed this exact request.
        with work_item.store.locked(work_item):
            raise ValueError(f"delivery conflict: {target}")
    folder = target.parent / (".trellis-delivery-" + uuid4().hex)
    receipt = {
        "request_id": key, "directory": str(target), "files": entries, "status": "pending",
        "temporary": str(folder), "stage": work_item.stage["id"], "acceptance": decision,
    }
    if batch:
        receipt["batch"] = batch
    work_item.ext("delivery")["deliveries"][key] = receipt
    work_item.changed("delivery-reserved", request_id=key, refs=list(entries))
    return work_item.response(**decision)


def prepare_staging(receipt):
    target = Path(receipt["directory"])
    folder = Path(receipt["temporary"])
    if receipt.get("batch"):
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.resolve() != target or os.path.lexists(target):
        raise ValueError(f"delivery conflict: {target}")
    folder.mkdir(mode=0o700)
    receipt["folder_id"] = folder_id(folder)


def copy_files(work_item, receipt):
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
        source = Path(work_item.artifacts.items[ref]["path"])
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
        receipt.update(status="cancelled", reason="work item cancelled before publication")


def recover(store, key):
    # Only the copier is serialized here. Other work item commands still make progress.
    with (store.directory / "delivery.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        work_item = store.load()
        if work_item.assignment:
            raise ValueError("main session required")
        receipt = work_item.ext("delivery")["deliveries"][key]
        if receipt["status"] != "pending":
            return replay(work_item, key)
        if work_item.data["status"] == "cancelling":
            authorize(work_item, "resume")
            cancel_pending(receipt)
            work_item.changed("delivery-" + receipt["status"], request_id=key)
            observe(work_item)
            store.commit(work_item)
            return work_item.response(receipt=receipt, ready=False, gaps=[receipt["reason"]])
        target = Path(receipt["directory"])
        if work_item.data["status"] == "blocked":
            return work_item.response(ready=False, gaps=["work item is blocked"])
        authorize(work_item, "deliver")
        decision = acceptance.evaluate(work_item, Selection("delivery", tuple(receipt["files"])))
        gaps = decision["gaps"]
        try:
            if not gaps and not os.path.lexists(target):
                copy_files(work_item, receipt)
                with store.locked(work_item):
                    if target.resolve() != target:
                        raise ValueError(f"delivery path changed: {target}")
                    publish_directory(Path(receipt["temporary"]), target)
                    sync_directory(target.parent)
            if not gaps:
                gaps = verify(work_item, receipt)
        except (FileExistsError, ValueError) as error:
            gaps = [str(error)]
        if gaps:
            discard_staging(receipt)
            receipt.update(status="conflict", reason="; ".join(gaps))
        else:
            receipt.update(status="signed", revision=work_item.base_revision + 1, acceptance=decision)
        work_item.changed("delivery-" + receipt["status"], request_id=key)
        observe(work_item)
        store.commit(work_item)
        return work_item.response(receipt=receipt, ready=not gaps, gaps=gaps)


@contextmanager
def staging(work, request_id):
    receipt = work.ext("delivery")["deliveries"][request_id]
    try:
        prepare_staging(receipt)
        yield
    except BaseException:
        if "folder_id" in receipt and request_id not in work.store.read()["extensions"]["delivery"]["deliveries"]:
            discard_staging(receipt)
        raise
