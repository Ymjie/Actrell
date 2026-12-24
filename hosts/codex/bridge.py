"""Correlate project-local Codex lifecycle events with durable assignment facts."""

import hmac
import json
import re

from trellis import Request, Runtime
from trellis.cli.commands import render_context, render_step
from trellis.hosts import Host
from trellis.hosts.member_entry import entry_targets, member_invocation
from trellis.kernel import read_json
from trellis.kernel.storage import write_json

MARKER = re.compile(r"\[trellis:(w-[0-9a-f]{32}):([0-9a-f]{32})\]")
WORK_ID = re.compile(r"\bw-[0-9a-f]{32}\b")


def target(arguments):
    message = arguments.get("message")
    if not isinstance(message, str):
        return None
    found = set(MARKER.findall(message) + entry_targets(message))
    return found.pop() if len(found) == 1 else None


def response_object(value, keys=("agent_id", "task_name")):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    if isinstance(value, list) and len(value) == 1:
        return response_object(value[0], keys)
    if isinstance(value, dict):
        if any(key in value for key in keys):
            return value
        for key in ("content", "text", "output", "result"):
            if key in value:
                return response_object(value[key], keys)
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


def command_work(event):
    """Identify one work item. Guidance always comes from a fresh context."""
    arguments = event.get("tool_input")
    if not isinstance(arguments, dict) or not isinstance(command := arguments.get("command"), str):
        return None
    if "trellis" not in command and "--work" not in command:
        return None
    response = str(event.get("tool_response", ""))
    ids = set(WORK_ID.findall(command))
    if "work_id" in response:
        ids.update(WORK_ID.findall(response))
    return unique(ids)


class Bridge:
    def __init__(self, project):
        self.host = Host("codex", project)
        self.runtime = Runtime(project)

    def snapshots(self, work_id=None):
        return self.runtime.host_snapshots(self.host.environment, work_id)

    def assignments(self, work_id=None):
        for handle, data in self.snapshots(work_id):
            for item in data["assignments"].values():
                yield handle, item

    def observe(self, handle, item, action, **fields):
        parent = item["parent"]
        key = handle.entry_key(parent) if parent != "main" else None
        request = Request(action, {"assignment": item["assignment_id"], **fields})
        return self.host.observe_assignment(handle.work_id, request, parent_id=parent, member_key=key)

    def bind(self, handle, item, launch):
        if item["status"] == "prepared" and launch.get("session_id") and launch.get("thread_id"):
            return self.observe(handle, item, "bind", session_id=launch["session_id"], thread_id=launch["thread_id"])
        return None

    def created(self, handle, item, session, thread):
        launch = item["launch"]
        result = self.observe(handle, item, "host:launch", **{
            **launch, "session_id": session, "thread_id": thread,
        })
        return self.bind(handle, item, result["launch"])

    def tool(self, event):
        tool = event.get("tool_name", "")
        if tool == "Bash":
            if event["hook_event_name"] == "PostToolUse":
                return self.after_command(event)
            return self.member_entry(event) if event.get("agent_id") else {}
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
        handle, item = match
        name = arguments.get("task_name")
        if event["hook_event_name"] == "PreToolUse":
            try:
                observation = self.observe(handle, item, "host:launch", parent_thread=parent, call_id=call_id, name=name)
                if observation["reused"]:
                    raise ValueError("creation call already recorded, check the existing session")
            except ValueError as error:
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                               "permissionDecisionReason": str(error)}}
            return {}
        launch = item.get("launch", {})
        if launch.get("parent_thread") != parent or launch.get("call_id") != call_id:
            return {}
        response = response_object(event.get("tool_response"))
        if agent := response.get("agent_id"):
            self.created(handle, item, agent, agent)
        elif (name and name == launch.get("name") and isinstance(path := response.get("task_name"), str)
              and path.rsplit("/", 1)[-1] == name):
            self.created(handle, item, path, launch.get("thread_id"))
        return {}

    def turn_file(self, event):
        turn = event.get("turn_id")
        folder = self.runtime.project.state / "codex"
        if (isinstance(turn, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", turn)
                and folder.resolve() == folder):
            return folder / (turn + ".json")

    def next_action(self, thread, work_id):
        if not thread or not isinstance(work_id, str) or not WORK_ID.fullmatch(work_id):
            return None
        for handle, data in self.snapshots(work_id):
            if data["active"] and data["main_threads"][-1] == thread:
                context = handle.execute(Request("context", {"brief": True}))
                return render_step(context)

    def after_command(self, event):
        thread = event.get("session_id")
        work_id = command_work(event)
        if not work_id or event.get("agent_id"):
            return {}
        step = self.next_action(thread, work_id)
        if not step:
            return {}
        # A later Stop must belong to the turn that actually performed this work.
        if path := self.turn_file(event):
            write_json(path, {"thread": thread, "work_id": work_id})
        # The CLI may already have shown this exact step. Keep Stop armed either way.
        reported = response_object(event.get("tool_response"), ("work_id",))
        guidance = reported.get("guidance")
        if reported.get("work_id") == work_id and isinstance(guidance, dict) and guidance.get("next") == step:
            return {}
        return injected("PostToolUse", {"work_id": work_id, "next": step})

    def stop(self, event):
        path = self.turn_file(event)
        if event.get("agent_id") or not path or not path.is_file() or path.is_symlink():
            return {}
        scope = read_json(path)
        thread = event.get("session_id")
        if scope.get("thread") != thread:
            return {}
        path.unlink(missing_ok=True)
        if event.get("stop_hook_active"):
            return {}
        work_id = scope.get("work_id")
        step = self.next_action(thread, work_id)
        if not step or not step.get("required"):
            return {}
        detail = json.dumps(step, ensure_ascii=False, separators=(",", ":"))
        return {"decision": "block", "reason": f"请按本轮授权继续 Trellis 工作项 {work_id}。下一步\n{detail}"}

    def member_entry(self, event):
        command = event.get("tool_input", {}).get("command", "")
        invocation = member_invocation(command)
        if not invocation:
            return {}
        work_id, key, credential = invocation
        for handle, data in self.snapshots(work_id):
            item = data["assignments"].get(key)
            if not item or item["status"] != "prepared":
                continue
            launch = item.get("launch", {})
            if not launch.get("name"):
                return {}
            parents = set(data["main_threads"])
            parents.add(launch["parent_thread"])
            if not event.get("session_id") or event["session_id"] not in parents:
                return {}
            if not hmac.compare_digest(credential, handle.entry_key(key)):
                return {}
            # Entry and creation can arrive in either order. Binding requires both.
            self.created(handle, item, launch.get("session_id"), event["agent_id"])
        return {}

    def member(self, thread):
        if not thread:
            return None
        return unique(
            (handle, item) for handle, item in self.assignments()
            if thread == (item.get("thread_id") or item.get("launch", {}).get("thread_id"))
        )

    def receive(self, thread, turn, message):
        if not turn or not isinstance(message, str) or not message.strip():
            return {}
        match = self.member(thread)
        if not match:
            return {}
        handle, item = match
        if item["status"] == "prepared":
            bound = self.bind(handle, item, item["launch"])
            if not bound:
                return {}
            item = bound["assignment"]
        if not item.get("bound_revision"):
            return {}
        self.observe(handle, item, "receive", session_id=item["session_id"], turn_id=turn, message=message)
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
        work = [handle.work_id for handle, data in self.snapshots()
                if data["active"] and data["main_threads"][-1] == thread]
        if not work:
            return {}
        summary = self.recover(work[0]) if len(work) == 1 else {"choose_work": work}
        return injected("SessionStart", summary)

    def start(self, thread, event):
        match = self.member(thread)
        if not match:
            return {}
        handle, item = match
        if item["status"] == "prepared":
            return {}
        key = item["assignment_id"]
        task = self.host.member_context(handle.work_id, key, handle.entry_key(key))
        return injected(event, render_context(task))

    def recover(self, work_id):
        for handle, data in self.snapshots(work_id):
            for item in data["assignments"].values():
                self.bind(handle, item, item.get("launch", {}))
            summary = handle.execute(Request("status", {"brief": False}))
            result = {k: summary[k] for k in ("work_id", "revision", "status", "current_stage", "assignment_progress",
                                               "pending_assignments", "pending_deliveries")}
            if summary["status"] == "active":
                result.update(architecture=summary["architecture"]["id"], instructions=summary["instructions"],
                              actions=summary["actions"])
            if step := render_step(summary):
                result["next"] = step
            return result
        raise ValueError("unknown work item for this host and project")

    def handle(self, event):
        name = event.get("hook_event_name")
        if name in ("PreToolUse", "PostToolUse"):
            return self.tool(event)
        if name == "SubagentStart":
            return self.start(event.get("agent_id"), name)
        if name == "SessionStart":
            return self.resume(event.get("session_id"))
        if name == "Stop":
            return self.stop(event)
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
