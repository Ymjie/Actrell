"""Correlate project-local Codex lifecycle events with durable assignment facts."""

import hmac
import json
import re
import shlex
from functools import partial

from trellis.catalog import Architecture
from trellis.presentation import render_context
from trellis.capabilities import HostAccess, Request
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
                store = HostAccess(self.host.environment, key, self.loader)
                data = store.read()
            except (ValueError, OSError):
                continue
            yield store, data

    def assignments(self, work_id=None):
        for store, data in self.stores(work_id):
            for item in data["extensions"]["delegation"]["assignments"].values():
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
        if tool == "Bash" and event["hook_event_name"] == "PreToolUse" and event.get("agent_id"):
            return self.member_entry(event)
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
                observation = self.observe(store, item, "host:launch", parent_thread=parent, call_id=call_id, name=name)
                if observation["reused"]:
                    raise ValueError("creation call already recorded, check the existing session with team")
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
        elif (name and name == launch.get("name") and isinstance(path := response.get("task_name"), str)
              and path.rsplit("/", 1)[-1] == name):
            self.created(store, item, path, launch.get("thread_id"))
        return {}

    def member_entry(self, event):
        command = event.get("tool_input", {}).get("command", "")
        matches = ENTRY.findall(command)
        if len(matches) != 1:
            return {}
        work_id, key = matches[0]
        try:
            args = shlex.split(command)
        except ValueError:
            return {}
        for store, data in self.stores(work_id):
            item = data["extensions"]["delegation"]["assignments"].get(key)
            if not item or item["status"] != "prepared":
                continue
            launch = item.get("launch", {})
            if not launch.get("name") or "context" not in args:
                return {}
            parents = {main.get("thread_id") for main in data["extensions"]["delegation"]["main_history"]}
            parents.add(launch["parent_thread"])
            if not event.get("session_id") or event["session_id"] not in parents:
                return {}
            entry = [arg for arg in args if arg.startswith("--member-key=") and arg.isascii()]
            if len(entry) != 1 or not hmac.compare_digest(entry[0], "--member-key=" + store.entry_key(key)):
                return {}
            # Entry and creation can arrive in either order. Binding requires both.
            self.created(store, item, launch.get("session_id"), event["agent_id"])
        return {}

    def member(self, thread):
        if not thread:
            return None
        return unique(
            (store, item, data["stages"][item["stage"]])
            for store, data in self.stores() for item in data["extensions"]["delegation"]["assignments"].values()
            if thread == (item.get("thread_id") or item.get("launch", {}).get("thread_id"))
        )

    def receive(self, thread, turn, message):
        if not turn or not isinstance(message, str) or not message.strip():
            return {}
        match = self.member(thread)
        if not match:
            return {}
        store, item, stage = match
        if item["status"] == "prepared":
            bound = self.bind(store, item, item["launch"])
            if not bound:
                return {}
            item = bound["assignment"]
        if not item.get("bound_revision") or "replies" not in stage["uses"]:
            return {}
        self.observe(store, item, "receive", session_id=item["session_id"], turn_id=turn, message=message)
        return {}

    def completed(self, params):
        item = params.get("item", {})
        parent = params.get("threadId")
        if not parent or not item.get("id"):
            return {}
        if item.get("type") == "collabAgentToolCall":
            receivers = item.get("receiverThreadIds", [])
            if (item.get("tool") != "spawnAgent" or item.get("status") != "completed"
                    or item.get("senderThreadId") != parent or len(receivers) != 1):
                return {}
            session = thread = receivers[0]
            name = None
        elif item.get("type") == "subAgentActivity" and item.get("kind") == "started":
            thread = item.get("agentThreadId")
            name = item.get("agentPath", "").rsplit("/", 1)[-1]
            if not name or not thread:
                return {}
            session = item["agentPath"]
        else:
            return {}
        candidates = [(s, a) for s, a in self.assignments()
                      if a.get("launch", {}).get("parent_thread") == parent]
        match = unique((s, a) for s, a in candidates if a["launch"]["call_id"] == item["id"])
        if name:
            if match and match[1]["launch"].get("name") != name:
                return {}
            # V2 activity IDs can be independent of native tool call IDs.
            if not match:
                match = unique((s, a) for s, a in candidates if a["launch"].get("name") == name
                               and name.endswith("_" + a["assignment_id"]))
        if match:
            if name and match[1]["launch"].get("session_id") == name:
                session = name
            self.created(*match, session, thread)
        return {}

    def resume(self, thread):
        if not thread:
            return {}
        if self.member(thread):
            return self.start(thread, "SessionStart")
        work = [store.work_id for store, data in self.stores()
                if data["extensions"]["delegation"]["main_history"][-1].get("thread_id") == thread
                and (data["status"] not in ("complete", "cancelled") or any(
                    item.get("host_cleanup") == "pending" for item in data["extensions"]["delegation"]["assignments"].values()))]
        if not work:
            return {}
        summary = self.recover(work[0]) if len(work) == 1 else {"choose_work": work}
        return injected("SessionStart", summary)

    def start(self, thread, event):
        match = self.member(thread)
        if not match:
            return {}
        store, item, _ = match
        if item["status"] == "prepared":
            return {}
        key = item["assignment_id"]
        task = self.host.member_context(store.work_id, self.loader, key, store.entry_key(key))
        return injected(event, render_context(task))

    def recover(self, work_id):
        for store, data in self.stores(work_id):
            for item in data["extensions"]["delegation"]["assignments"].values():
                self.bind(store, item, item.get("launch", {}))
            summary = store.execute(Request("status"))
            return {k: summary[k] for k in ("work_id", "revision", "status", "assignment_progress",
                                             "pending_assignments", "pending_host_cleanup", "pending_deliveries")}
        raise ValueError("unknown work item for this host and project")

    def handle(self, event):
        name = event.get("hook_event_name")
        if name in ("PreToolUse", "PostToolUse"):
            return self.tool(event)
        if name == "SubagentStart":
            return self.start(event.get("agent_id"), name)
        if name == "SessionStart":
            return self.resume(event.get("session_id"))
        if name == "SubagentStop":
            return self.receive(event.get("agent_id"), event.get("turn_id"), event.get("last_assistant_message"))
        params = event.get("params", {})
        if event.get("method") == "item/completed":
            return self.completed(params)
        if event.get("method") == "turn/completed":
            turn = params.get("turn", {})
            if turn.get("status") != "completed":
                return {}
            for item in reversed(turn.get("items", [])):
                if item.get("type") == "agentMessage" and item.get("phase") in (None, "final_answer"):
                    return self.receive(params.get("threadId"), turn.get("id"), item.get("text"))
        return {}
