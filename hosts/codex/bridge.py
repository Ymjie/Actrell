"""Correlate project-local Codex lifecycle events with durable assignment facts."""

import json
import re
from functools import partial

from trellis.cli.models import Architecture
from trellis.cli.work_item import render_context
from trellis.core import Request
from trellis.core.executor import execute
from trellis.core.state import Store
from trellis.hosts import Host

MARKER = re.compile(r"\[trellis:(w-[0-9a-f]{32}):([0-9a-f]{32})\]")
ENTRY = re.compile(r"--work (w-[0-9a-f]{32}) --as ([0-9a-f]{32}) --member-key=")


def target(arguments):
    message = arguments.get("message")
    if not isinstance(message, str):
        return None
    found = set(MARKER.findall(message) + ENTRY.findall(message))
    return found.pop() if len(found) == 1 else None


def response_object(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    if isinstance(value, list) and len(value) == 1:
        return response_object(value[0])
    if isinstance(value, dict):
        if "agent_id" in value or "task_name" in value:
            return value
        for key in ("content", "text", "output", "result"):
            if key in value:
                return response_object(value[key])
    return {}


def injected(event, value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": "Trellis 任务说明\n" + text}}


def unique(iterable):
    iterator = iter(iterable)
    first = next(iterator, None)
    if first is not None and next(iterator, None) is None:
        return first
    return None


class Bridge:
    def __init__(self, project):
        self.project = project
        self.host = Host("codex", project)
        self.loader = partial(Architecture, project=project)

    def stores(self, work_id=None):
        folder = self.project.state / "work"
        ids = [work_id] if work_id else (path.name for path in folder.glob("w-*") if not path.is_symlink())
        for key in ids:
            try:
                store = Store(self.host.environment, key, self.loader)
                data = store.read()
            except (ValueError, OSError):
                continue
            yield store, data

    def assignments(self, work_id=None):
        for store, data in self.stores(work_id):
            for item in data["assignments"].values():
                yield store, item

    def observe(self, store, item, action, **fields):
        parent = item["parent"]
        key = store.entry_key(parent) if parent != "main" else None
        request = Request(action, {"assignment": item["assignment_id"], **fields})
        return self.host.observe_assignment(store.work_id, self.loader, request, parent_id=parent, member_key=key)

    def bind(self, store, item, launch):
        if item["status"] == "prepared" and launch.get("session_id") and launch.get("thread_id"):
            return self.observe(store, item, "bind", session_id=launch["session_id"], thread_id=launch["thread_id"])
        return None

    def created(self, store, item, session, thread):
        launch = item["launch"]
        result = self.observe(store, item, "host:launch", **{
            **launch, "session_id": session, "thread_id": thread,
        })
        return self.bind(store, item, result["launch"])

    def tool(self, event):
        tool = event.get("tool_name", "")
        if not tool.endswith("spawn_agent") and tool not in ("Agent", "SpawnAgent"):
            return {}
        arguments = event.get("tool_input", {})
        if not isinstance(arguments, dict) or not (pair := target(arguments)):
            return {}
        work_id, key = pair
        call_id = event.get("tool_use_id")
        parent = event.get("agent_id") or event.get("session_id")
        if not call_id or not parent:
            return {}
        match = unique((s, a) for s, a in self.assignments(work_id) if a["assignment_id"] == key)
        if not match:
            return {}
        store, item = match
        name = arguments.get("task_name")
        if event["hook_event_name"] == "PreToolUse":
            try:
                self.observe(store, item, "host:launch", parent_thread=parent, call_id=call_id, name=name)
            except ValueError as error:
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                               "permissionDecisionReason": str(error)}}
            return {}
        launch = item.get("launch", {})
        if launch.get("parent_thread") != parent or launch.get("call_id") != call_id:
            return {}
        response = response_object(event.get("tool_response"))
        if not isinstance(response, dict):
            return {}
        if agent := response.get("agent_id"):
            self.created(store, item, agent, agent)
        elif name and response.get("task_name") == name:
            self.created(store, item, name, launch.get("thread_id"))
        return {}

    def member(self, thread):
        if not thread:
            return None
        return unique((s, item) for s, item in self.assignments()
                      if thread == (item.get("thread_id") or item.get("launch", {}).get("thread_id")))

    def start(self, thread, event):
        match = self.member(thread)
        if not match:
            return {}
        store, item = match
        if item["status"] == "prepared":
            return {}
        key = item["assignment_id"]
        task = self.host.member_context(store.work_id, self.loader, key, store.entry_key(key))
        return injected(event, render_context(task))

    def recover(self, work_id):
        for store, data in self.stores(work_id):
            for item in data["assignments"].values():
                self.bind(store, item, item.get("launch", {}))
            summary = execute(store, Request("status"))
            return {k: summary[k] for k in ("work_id", "revision", "status", "assignment_progress",
                                             "pending_assignments", "pending_host_cleanup", "pending_deliveries")}
        raise ValueError("unknown work item for this host and project")

    def handle(self, event):
        name = event.get("hook_event_name")
        if name in ("PreToolUse", "PostToolUse"):
            return self.tool(event)
        if name == "SubagentStart":
            return self.start(event.get("agent_id"), name)
        return {}
