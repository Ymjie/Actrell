"""Cache a file digest and recheck the file identity before commit."""

import hashlib
import stat
from pathlib import Path


def fingerprint(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"expected a file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def file_identity(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
        raise ValueError(f"expected a regular file at its registered path: {path}")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class Fingerprints:
    """Short-lived cache for a single validated snapshot, never persisted."""

    def __init__(self):
        self.files = {}

    def digest(self, path: Path):
        if path not in self.files:
            before = file_identity(path)
            value = fingerprint(path)
            if before != file_identity(path):
                raise ValueError(f"file changed during verification: {path}")
            self.files[path] = before, value
        return self.files[path][1]

    def verify(self):
        for path, (before, _) in self.files.items():
            if before != file_identity(path):
                raise ValueError(f"file changed before commit: {path}")
