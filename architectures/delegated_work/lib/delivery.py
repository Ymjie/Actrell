"""Reserve and recover the signature for a delivery request."""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from ....kernel.declarations import identifier
from ....kernel.errors import InvalidState
from ....kernel.storage import sync_directory
from . import files
from ....kernel.access import authorize
from .artifacts import overlaps
from .selection import Selection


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


def replay(work_item, key):
    receipt = work_item.state["deliveries"][key]
    if receipt["status"] == "pending":
        return recover(work_item.store, key)
    gaps = files.verify(work_item, receipt) if receipt["status"] == "signed" else [receipt["reason"]]
    if work_item.artifacts.stale(receipt["files"]):
        gaps.append("delivery sources are stale")
    return work_item.response(receipt=receipt, reused=True, ready=not gaps, gaps=gaps)


def reserve(work_item, call):
    args = call.params
    key = call.request_id
    batch = identifier(args["batch_dir"]) if args["batch_dir"] is not None else None
    entries = manifest(work_item, args["ref"])
    decision = work_item.model.assess(work_item, Selection("delivery", tuple(entries)))
    if not decision["ready"]:
        work_item.discard()
        return work_item.response(**decision)
    root = Path(work_item.state["delivery_dir"])
    target = root / batch if batch else root
    if target.resolve() != target or os.path.lexists(target) or any(
        overlaps(target, Path(item["directory"])) and item["status"] == "pending"
        for item in work_item.state["deliveries"].values()
    ):
        # Another process may already have signed this exact request.
        with work_item.store.locked(work_item):
            raise ValueError(f"delivery conflict: {target}")
    folder = target.parent / (".trellis-delivery-" + uuid4().hex)
    receipt = {
        "request_id": key, "directory": str(target), "files": entries, "status": "pending",
        "temporary": str(folder), "acceptance": decision,
    }
    if batch:
        receipt["batch"] = batch
    work_item.state["deliveries"][key] = receipt
    work_item.changed("delivery-reserved", request_id=key, refs=list(entries))
    return work_item.response(**decision)


def cancel_pending(receipt):
    target = Path(receipt["directory"])
    discarded = files.discard_staging(receipt)
    if os.path.lexists(target):
        receipt.update(status="conflict", reason=f"delivery target exists after cancellation: {target}")
    elif not discarded:
        receipt.update(status="conflict", reason=f"delivery staging changed after cancellation: {receipt['temporary']}")
    else:
        receipt.update(status="cancelled", reason="work item cancelled before publication")


def publish_staged(work, receipt, target):
    files.copy_files(work, receipt)
    with work.store.locked(work):
        if target.resolve() != target:
            raise ValueError(f"delivery path changed: {target}")
        files.publish_directory(Path(receipt["temporary"]), target)
        sync_directory(target.parent)


def publish(work, receipt, target):
    try:
        if not os.path.lexists(target):
            publish_staged(work, receipt, target)
        return files.verify(work, receipt)
    except (FileExistsError, ValueError) as error:
        return [str(error)]


def recover(store, key):
    # Only the copier is serialized here. Other work item commands still make progress.
    with (store.directory / "delivery.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        work_item = store.load()
        if work_item.assignment:
            raise ValueError("main session required")
        receipt = work_item.state["deliveries"][key]
        if receipt["status"] != "pending":
            return replay(work_item, key)
        if work_item.data["status"] == "cancelling":
            authorize(work_item, "resume")
            cancel_pending(receipt)
            work_item.changed("delivery-" + receipt["status"], request_id=key)
            store.commit(work_item)
            return work_item.response(receipt=receipt, ready=False, gaps=[receipt["reason"]])
        target = Path(receipt["directory"])
        if work_item.data["status"] == "blocked":
            return work_item.response(ready=False, gaps=["work item is blocked"])
        authorize(work_item, "deliver")
        decision = work_item.model.assess(work_item, Selection("delivery", tuple(receipt["files"])))
        gaps = decision["gaps"]
        if not gaps:
            gaps = publish(work_item, receipt, target)
        if gaps:
            files.discard_staging(receipt)
            receipt.update(status="conflict", reason="; ".join(gaps))
        else:
            receipt.update(status="signed", revision=work_item.base_revision + 1, acceptance=decision)
        work_item.changed("delivery-" + receipt["status"], request_id=key)
        store.commit(work_item)
        return work_item.response(receipt=receipt, ready=not gaps, gaps=gaps)


@contextmanager
def staging(work, request_id):
    receipt = work.state["deliveries"][request_id]
    try:
        files.prepare_staging(receipt)
        yield
    except BaseException:
        if "folder_id" in receipt and request_id not in work.store.read()["state"]["deliveries"]:
            files.discard_staging(receipt)
        raise


def check_delivery(work, action):
    if not work.state["delivery_dir"]:
        raise InvalidState("missing delivery directory")


def signed_status(work_item, call, info, resume):
    args = call.params
    signed = work_item.state.get("delivery_ids", [])
    if signed:
        receipts = {key: work_item.state["deliveries"][key] for key in signed}
        if not resume and args["brief"] and not (args["deliver"] or args["delivery"]):
            info["delivery_ids"] = signed
            batches = {
                key: {
                    "directory": receipt["directory"],
                    "files": {
                        ref: {"path": item["path"], "digest": item["digest"]} for ref, item in receipt["files"].items()
                    },
                }
                for key, receipt in receipts.items()
            }
            if len(signed) == 1:
                receipt = batches[signed[0]]
                info["delivery"] = signed[0]
                info["delivery_dir"] = receipt["directory"]
                info["delivered_files"] = receipt["files"]
            else:
                info["delivery_batches"] = batches
        elif resume or not args["brief"]:
            info["delivery_ids"] = signed
        info["delivery_issues"] = [
            issue for receipt in receipts.values() for issue in files.verify(work_item, receipt)
        ]
        if work_item.artifacts.stale(work_item.state["deliver"]):
            info["delivery_issues"].append("delivery sources are stale")
