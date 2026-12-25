"""Install, remove or execute the Trellis hooks in one Codex project."""

import argparse
import fcntl
import json
import os
import shlex
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

SCRIPT = Path(__file__).resolve()
if __name__ == "__main__":
    sys.path.insert(0, str(SCRIPT.parents[3]))

from trellis.hosts.codex.bridge import Bridge
from trellis.kernel import parse_object, read_json
from trellis.project import Project

EVENTS = ("PreToolUse", "PostToolUse", "SubagentStart", "SubagentStop", "SessionStart")


@contextmanager
def directory_lock(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def managed(group, suffix):
    commands = group.get("hooks", [])
    if len(commands) != 1 or commands[0].get("type") != "command":
        return False
    try:
        return shlex.split(commands[0]["command"])[1:] == suffix
    except (KeyError, ValueError):
        return False


def normalized(group):
    # Python may report either an interpreter symlink or its resolved path.
    hook, = group["hooks"]
    executable, *args = shlex.split(hook["command"])
    return {**group, "hooks": [{**hook, "command": [os.path.realpath(executable), *args]}]}


def configure(project, operation):
    path = project.root / ".codex/hooks.json"
    if operation != "enable" and not path.exists():
        return {"enabled": False, "path": str(path)}
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.parent.resolve() != path.parent:
        raise ValueError("expected a project-local hooks.json")
    suffix = ["-IBS", str(SCRIPT), "event", "--project", str(project.root)]
    command = shlex.join([sys.executable, *suffix])
    with directory_lock(path.parent):
        document = read_json(path) if path.exists() else {}
        hooks = document.setdefault("hooks", {})
        found = []
        for name in (*EVENTS, "Stop"):
            groups = hooks.get(name, [])
            installed = {"hooks": [{"type": "command", "command": command, "timeout": 10}]}
            if name == "PostToolUse":
                installed["matcher"] = "(spawn_agent|SpawnAgent|^Agent$)"
            elif name == "PreToolUse":
                installed["matcher"] = "(spawn_agent|SpawnAgent|^Agent$|^Bash$)"
            existing = [group for group in groups if managed(group, suffix)]
            if operation == "status":
                if name in EVENTS and len(existing) == 1 and normalized(existing[0]) == normalized(installed):
                    found.append(name)
            else:
                groups = [group for group in groups if group not in existing]
                if operation == "enable" and name in EVENTS:
                    groups.append(installed)
                if groups:
                    hooks[name] = groups
                elif existing:
                    hooks.pop(name)
        if operation != "status":
            with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete_on_close=False) as tmp:
                json.dump(document, tmp, ensure_ascii=False, allow_nan=False, indent=2)
                tmp.write("\n")
                tmp.flush()
                os.fsync(tmp.fileno())
                os.replace(tmp.name, path)
        return {"enabled": operation == "enable" or operation == "status" and len(found) == len(EVENTS),
                "path": str(path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enable", "disable", "status", "event", "recover"))
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--work")
    args = parser.parse_args()
    project = Project(args.project)
    if args.action == "event":
        event = parse_object(sys.stdin.read())
        if (event.get("hook_event_name") == "PreToolUse" and event.get("tool_name") == "Bash"
                and not event.get("agent_id")):
            return {}
        if event.get("cwd") and not Path(event["cwd"]).resolve().is_relative_to(project.root):
            return {}
        return Bridge(project).handle(event)
    if args.action == "recover":
        if not args.work:
            parser.error("recover requires --work")
        return Bridge(project).recover(args.work)
    return configure(project, args.action)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except (OSError, ValueError) as error:
        print(f"trellis: {error}", file=sys.stderr)
        raise SystemExit(1)
