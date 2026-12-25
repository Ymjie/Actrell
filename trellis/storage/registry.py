"""Built-in storage implementations, loaded on demand."""

import os
import stat
from importlib import import_module
from pathlib import Path

from ..kernel.errors import InvalidState


def file_supported():
    try:
        import fcntl
    except ImportError:
        return False
    return hasattr(fcntl, "flock") and hasattr(os, "O_DIRECTORY")


def existing_backend(path):
    # A concurrent creator may publish the path between two filesystem calls.
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if stat.S_ISDIR(mode):
        return "file"
    if stat.S_ISREG(mode):
        return "sqlite"
    raise InvalidState(f"unsupported storage path: {path}")


def select_backend(root, settings):
    path = root / Path(settings["path"])
    backend = settings["backend"]
    existing = existing_backend(path)
    if backend == "auto":
        backend = existing or ("file" if file_supported() else "sqlite")
    elif existing and existing != backend:
        raise InvalidState(f"{path} requires {existing} storage, configured {backend}")

    if backend == "file":
        if not file_supported():
            raise InvalidState("file storage requires POSIX directory sync and fcntl.flock")
        from .file import FileStorage
        return backend, FileStorage(path, settings["timeout_ms"])

    try:
        import_module("sqlite3")
    except ImportError as error:
        raise InvalidState("sqlite storage requires Python with the sqlite3 module") from error
    from .sqlite import SQLiteStorage
    return backend, SQLiteStorage(path, settings["timeout_ms"])
