"""Shared work items and addressed messages. Goal transactions serialize edits."""
from __future__ import annotations

import argparse
from pathlib import Path
from uuid import uuid4

from trellis.catalog import read_json
from trellis.operations import write_json


def work(path: Path, actor: dict, goal: dict, arguments: list[str]) -> dict:
    parser = argparse.ArgumentParser(prog="work")
    commands = parser.add_subparsers(dest="action", required=True)
    show = commands.add_parser("list")
    show.add_argument("--since", type=int)
    for name in ("offer", "note", "challenge", "message", "claim", "release", "done", "resolve"):
        command = commands.add_parser(name)
        if name in ("claim", "release", "done", "resolve"):
            command.add_argument("item")
        if name == "message":
            command.add_argument("to")
        if name != "claim":
            command.add_argument("text")
    args = parser.parse_args(arguments)
    board = read_json(path) if path.exists() else {"items": {}, "events": []}
    events = board["events"]
    items = board["items"]
    sender = actor["id"]
    action = args.action
    if action == "list":
        start = args.since or 0
        if not 0 <= start <= len(events):
            raise ValueError("invalid board cursor")
        visible = [e for e in events[start:] if e.get("to") in (None, sender) or e["actor"] == sender]
        return {"cursor": len(events), "events": visible, "items": items if args.since is None else {}}

    event = {"actor": sender, "action": action}
    if hasattr(args, "text"):
        if not args.text.strip():
            raise ValueError("missing message or reason")
        event["text"] = args.text
    if action == "message":
        target = goal["assignments"].get(args.to, {})
        if args.to != "main" and target.get("status") != "bound":
            raise ValueError("unknown or inactive recipient")
        event["to"] = args.to
    elif action in ("offer", "challenge"):
        key = uuid4().hex
        items[key] = {"id": key, "kind": action, "text": args.text, "owner": None, "state": "open"}
        event["item"] = key
    elif hasattr(args, "item"):
        item = items.get(args.item)
        if not item or item["state"] == "done":
            raise ValueError("unknown or closed item")
        if action == "resolve":
            if sender != "main" or item["kind"] != "challenge":
                raise ValueError("main resolves challenges")
            item.update(state="done", result=args.text)
        elif action == "claim":
            if item["state"] != "open":
                raise ValueError("already claimed")
            item.update(state="claimed", owner=sender)
        elif item["state"] != "claimed" or sender not in (item["owner"], "main"):
            raise ValueError("work belongs to another member")
        elif action == "release":
            item.update(state="open", owner=None)
        elif item["kind"] == "challenge":
            raise ValueError("use resolve for challenges")
        else:
            item.update(state="done", result=args.text)
        event["item"] = item["id"]
        event["state"] = item["state"]
    events.append(event)
    write_json(path, board)
    return {"cursor": len(events), **event}
