"""Convert an offline format-2 goal to a format-3 work item."""

import fcntl
import shutil
import tempfile
from pathlib import Path

from ..core.declarations import identifier, read_json
from ..core.delivery import publish_directory
from ..core.storage import sync_directory, write_json


def migrate(host, work_id):
    key = identifier(work_id)
    project = host.project
    source = project.state / "goals" / key
    archive = project.state / "archive" / "goals" / key
    target = project.state / "work" / key
    if target.exists() or target.is_symlink():
        raise ValueError(f"work item already exists: {key}")
    if source.exists() and archive.exists():
        raise ValueError(f"both live and archived legacy records exist: {key}")
    original = source if source.exists() else archive
    if original.is_symlink():
        raise ValueError("legacy goal directory must not be a symbolic link")
    with (original / "goal.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read_json(original / "goal.json")
        if type(data.get("schema_version")) is not int or data["schema_version"] != 2 or (
            data.get("goal_id") != key or data.get("project") != str(project.root)
        ):
            raise ValueError("expected a format-2 goal in this project")
        if data.get("host") != host.name:
            raise ValueError("select the legacy goal's host adapter")
        if any(item["status"] in ("prepared", "bound") for item in data["assignments"].values()) or any(
            item["status"] == "pending" for item in data["deliveries"].values()
        ):
            raise ValueError("finish or withdraw running assignments and recover pending deliveries with the previous release first")
        data.pop("goal_id")
        data.pop("available", None)
        data.update(schema_version=3, work_id=key, host_features=sorted(host.supported), recovery_actions=list(host.recovery_actions))
        for item in data["assignments"].values():
            if "goal_id" in item:
                item["work_id"] = item.pop("goal_id")
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        archive.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".migration-") as staging:
            prepared = Path(staging) / "item"
            prepared.mkdir(mode=0o700)
            (prepared / "goal.lock").touch(mode=0o600)
            architecture = original / "architecture"
            if architecture.exists():
                shutil.copytree(architecture, prepared / "architecture", symlinks=True)
            write_json(prepared / "work.json", data)
            if original == source:
                publish_directory(source, archive)
                sync_directory(source.parent)
                sync_directory(archive.parent)
            publish_directory(prepared, target)
            sync_directory(target.parent)
    return {"work_id": key, "schema_version": 3, "revision": data["revision"], "archive": str(archive)}
