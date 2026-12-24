"""Verify and stage a directory, then publish it exclusively."""

import ctypes
import fcntl
import os
import shutil
import sys
from pathlib import Path

from ...kernel.storage import sync_directory
from ..provenance.fingerprints import fingerprint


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
        publish_locked(source, target)
        return
    if code:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(target))


def publish_locked(source, target):
    # Serialize cooperative publishers on other POSIX hosts.
    fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if os.path.lexists(target):
            raise FileExistsError(f"delivery conflict: {target}")
        source.rename(target)
    finally:
        os.close(fd)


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
