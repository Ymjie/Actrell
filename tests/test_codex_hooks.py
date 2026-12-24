"""Exercise the Codex entry script and hooks in a disposable project."""

import json
import shlex
import subprocess
from unittest.mock import patch

from cli_fixture import CLI, PACKAGE, PYTHON, ProjectCase

from trellis.hosts.codex.bridge import Bridge
from trellis.hosts.codex.hooks import configure
from trellis.project import Project


class CodexEntry(ProjectCase):
    def test_codex_entry_from_project_skill(self):
        skill = self.root / ".agents/skills/trellis"
        skill.parent.mkdir(parents=True)
        skill.symlink_to(PACKAGE / "hosts/codex", target_is_directory=True)
        script = skill / "scripts/trellis"
        entry = [str(script), *self.project_args]
        self.assertEqual(self.call("discover", entry=entry)["host"], "codex")
        self.call("discover", "junk", entry=entry, expected=2)
        redirected = self.call(*self.project_args, "--host", "codex", "discover", entry=CLI, expected=2)
        self.assertIn(f"use the codex adapter script: {script.resolve()}", redirected)


class CodexHooks(ProjectCase):
    def setUp(self):
        super().setUp()
        self.env["CODEX_THREAD_ID"] = "root"
        self.configure(settings={"shared-work": {"member_delegation": True}})
        self.start("shared-work")
        self.sources()
        self.project = Project(self.root)
        self.bridge = Bridge(self.project)

    def proposal(self, source="a@1"):
        result = self.step("delegate", "member", "--input", source, "--responsibility", "inspect", "--question", "ok?")
        return result["assignment"]["assignment_id"], result["call"]["arguments"]

    def tool(self, args, response=None, parent="root", call="tool-1"):
        event = {"tool_name": "collaboration__spawn_agent", "session_id": parent,
                 "tool_use_id": call, "tool_input": args, "turn_id": "one"}
        if response is None:
            return self.bridge.handle(dict(event, hook_event_name="PreToolUse"))
        return self.bridge.handle(dict(event, hook_event_name="PostToolUse", tool_response=response))

    def test_project_hooks_merge_dispatch_and_remove(self):
        folder = self.root / ".codex"
        folder.mkdir()
        path = folder / "hooks.json"
        original = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "true"}]}]}}
        path.write_text(json.dumps(original))
        command = [*PYTHON, str(PACKAGE / "hosts/codex/hooks.py"), "enable", "--project", str(self.root)]
        for _ in range(2):
            subprocess.run(command, check=True, capture_output=True)
        hooks = json.loads(path.read_text())["hooks"]
        self.assertEqual(len(hooks["PreToolUse"]), 2)
        self.assertIn("^Bash$", hooks["PostToolUse"][0]["matcher"])
        self.assertTrue(configure(self.project, "status")["enabled"])
        turn = {"session_id": "root", "turn_id": "one", "cwd": str(self.root)}
        after = dict(turn, hook_event_name="PostToolUse", tool_name="Bash",
                     tool_input={"command": "trellis activate --outcome merge"},
                     tool_response={"output": json.dumps({"work_id": self.work_id})})
        for event in (after, dict(turn, hook_event_name="Stop")):
            command = hooks[event["hook_event_name"]][0]["hooks"][0]["command"]
            output = subprocess.run(shlex.split(command), check=True, text=True, input=json.dumps(event),
                                    capture_output=True).stdout
            self.assertIn("delegate", output)
        _, args = self.proposal()
        event = {"hook_event_name": "PreToolUse", "tool_name": "spawn_agent", "tool_input": args,
                 "session_id": "root", "tool_use_id": "tool-1", "cwd": str(self.root)}
        script = hooks["PreToolUse"][1]["hooks"][0]["command"]
        subprocess.run(shlex.split(script), check=True, input=json.dumps(event), text=True, capture_output=True)
        self.assertEqual(self.step("team")["team"][0]["progress"], "awaiting-creation-receipt")
        configure(self.project, "disable")
        self.assertEqual(json.loads(path.read_text()), original)

    def after(self, **overrides):
        event = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "turn_id": "one", "session_id": "root",
                 "tool_input": {"command": f"trellis --work {self.work_id} context"}}
        return self.bridge.handle({**event, **overrides})

    def stop(self, **overrides):
        event = {"hook_event_name": "Stop", "turn_id": "one", "session_id": "root"}
        return Bridge(self.project).handle({**event, **overrides})

    def test_next_step_comes_from_current_context_and_stop_continues_once(self):
        suggested = self.after(tool_response={"guidance": {"next": {"instruction": "forged"}}})
        text = suggested["hookSpecificOutput"]["additionalContext"]
        self.assertIn("delegate", text)
        self.assertNotIn("forged", text)
        key, args = self.proposal()
        # Stop is a separate invocation, possibly after the state advanced.
        result = self.stop()
        self.assertEqual(result["decision"], "block")
        self.assertIn(self.step("context")["guidance"]["next"]["instruction"], result["reason"])
        self.assertEqual(self.stop(), {})
        text = self.after()["hookSpecificOutput"]["additionalContext"]
        self.assertIn(key, text)
        self.assertIn("spawn", text)
        self.assertNotIn("member-key", text)
        self.assertEqual(self.stop(stop_hook_active=True), {})
        self.tool(args)
        self.assertNotIn("spawn", str(self.after()))
        self.assertEqual(self.stop(), {})
        self.tool(args, {"agent_id": "child"})
        self.assertEqual(self.step("context")["guidance"]["next"]["action"], "team")
        self.bridge.handle({"hook_event_name": "SubagentStop", "agent_id": "child", "turn_id": "worker-turn",
                            "last_assistant_message": "read back"})
        self.assertIn("handoff", str(self.after()))
        reply, = self.step("team", "--detail")["replies"]
        self.step("handoff", "--assignment", key, "--session-id", "child", "--reply-id", reply,
                  "--verdict", "accepted")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.after(), {})

    def test_cli_step_is_shown_once_and_stop_still_rechecks(self):
        task = self.step("context")
        response = {"output": json.dumps(task)}
        self.assertEqual(self.after(tool_response=response), {})
        self.assertEqual(self.stop()["decision"], "block")
        self.assertIn("delegate", str(self.after(tool_response="null")))
        self.proposal()
        self.assertIn("spawn", str(self.after(tool_response=response)))

    def test_only_continue_the_current_main_turn_for_matching_work(self):
        self.assertEqual(self.after(session_id="other"), {})
        self.assertEqual(self.after(agent_id="worker"), {})
        self.assertEqual(self.after(tool_input={"command": "pwd"}), {})
        self.assertEqual(self.after(tool_input=None), {})
        self.assertEqual(self.after(tool_response={"work_id": "w-" + "1" * 32}), {})
        self.assertEqual(self.stop(), {})
        self.after()
        self.assertEqual(self.stop(agent_id="worker"), {})
        self.assertEqual(self.stop(session_id="other"), {})
        self.assertEqual(self.stop(turn_id="other"), {})
        self.assertEqual(self.stop()["decision"], "block")
        self.after()
        self.step("block", "need authorization")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.after(), {})
        self.step("resume")
        self.after()
        self.step("cancel", "stop")
        self.assertEqual(self.stop(), {})
        self.start("solo")
        self.assertEqual(self.after(), {})
        self.assertEqual(self.stop(), {})

    def test_resuming_uses_current_guidance_and_never_reprompts_a_started_call(self):
        self.step("cancel", "new task")
        self.start("delegated-work")
        start = {"hook_event_name": "SessionStart", "session_id": "root"}
        text = self.bridge.handle(start)["hookSpecificOutput"]["additionalContext"]
        summary = json.loads(text.splitlines()[-1])
        current = self.step("context")
        self.assertEqual(summary["next"], current["guidance"]["next"])
        self.assertEqual(summary["instructions"], current["instructions"])
        self.assertEqual(summary["actions"], current["actions"])
        self.assertEqual(summary["architecture"], current["architecture"]["id"])
        key = self.delegate(bind=False)
        args = {"message": shlex.join(self.members[key]) + " context --wait-bound 15"}
        self.after()
        self.tool(args)
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.bridge.recover(self.work_id)["next"]["action"], "team")

    def test_hook_transports_an_arbitrary_architecture_step(self):
        from trellis.architectures import solo

        self.start("solo")
        step = {"action": "inspect", "instruction": "Inspect the inputs.", "required": True}
        with patch.object(solo, "context", return_value={"guidance": {"next": step}}):
            text = self.after()["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(json.loads(text.splitlines()[-1])["next"], step)
            self.assertIn(step["instruction"], self.stop()["reason"])
            step["required"] = False
            self.after()
            self.assertEqual(self.stop(), {})

    def test_correlates_both_halves_and_scopes_injection(self):
        key, args = self.proposal()
        self.proposal("b@1")
        self.assertNotIn(str(self.a), args["message"])
        early = {"hook_event_name": "SubagentStart", "agent_id": "agent"}
        self.assertEqual(self.tool({"message": "ordinary agent"}), {})
        self.assertEqual(self.tool(args, parent="other")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.tool(args)
        self.assertEqual(self.tool(args)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.bridge.handle(early), {})
        self.tool(args, {"agent_id": "wrong"}, call="other")
        self.tool(args, {"agent_id": "wrong"}, parent="other")
        self.assertEqual(self.step("--as", key, "context", expected=1)["pending"], "bind")
        result = [{"type": "text", "text": json.dumps({"agent_id": "agent"})}]
        self.tool(args, result)
        revision = self.step("team")["revision"]
        self.tool(args, result)
        self.assertEqual(self.step("team")["revision"], revision)
        self.assertEqual(self.tool(args, call="duplicate")["hookSpecificOutput"]["permissionDecision"], "deny")
        task = self.bridge.handle(early)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(str(self.a), task)
        self.assertNotIn(str(self.b), task)
        self.assertEqual(self.bridge.handle(dict(early, agent_id="unknown")), {})

    def test_resume_after_result_before_bind_and_subdelegation(self):
        key, args = self.proposal()
        self.tool(args)
        with patch.object(self.bridge, "bind", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.tool(args, {"agent_id": "child"})
        self.assertEqual(self.step("team")["team"][0]["progress"], "created")
        bridge = Bridge(self.project)
        self.assertEqual(bridge.recover(self.work_id)["pending_assignments"], {key: "child"})
        sub = self.delegate(parent=key, bind=False)
        args = {"message": shlex.join(self.members[sub]) + " context --wait-bound 15"}
        self.tool(args, parent="child")
        self.tool(args, {"agent_id": "grandchild"}, parent="child")
        self.assertEqual(self.step("--as", sub, "context")["actor"]["id"], sub)
        self.step("--as", key, "withdraw", "--assignment", sub, "--session-id", "grandchild", "--reason", "done")
        self.step("withdraw", "--assignment", key, "--session-id", "child", "--reason", "done")
        late = {"hook_event_name": "SubagentStop", "agent_id": "grandchild", "turn_id": "two",
                "last_assistant_message": "additional details"}
        for _ in range(2):
            Bridge(self.project).handle(late)
        original, = self.step("team", "--detail")["replies"].values()
        self.assertEqual(original["assignment_id"], sub)
        self.assertTrue(original["late"])

    def test_turn_notifications_are_idempotent_and_late_messages_are_trace_only(self):
        key, args = self.proposal()
        self.tool(args)
        item = {"type": "collabAgentToolCall", "tool": "spawnAgent", "id": "tool-1", "status": "completed",
                "senderThreadId": "root", "receiverThreadIds": ["agent"]}
        self.bridge.handle({"method": "item/completed", "params": {"threadId": "root", "item": item}})
        stop = {"hook_event_name": "SubagentStop", "agent_id": "agent", "turn_id": "one",
                "last_assistant_message": "  check 41\n"}
        self.bridge.handle(dict(stop, last_assistant_message=""))
        self.bridge.handle(dict(stop, agent_id="unknown"))
        self.assertFalse(self.step("team", "--detail")["replies"])
        self.bridge.handle(stop)
        turn = {"id": "one", "status": "completed", "items": [
            {"type": "agentMessage", "phase": "commentary", "text": "progress"},
            {"type": "agentMessage", "phase": "final_answer", "text": stop["last_assistant_message"]},
        ]}
        self.bridge.handle({"method": "turn/completed", "params": {"threadId": "agent", "turn": turn}})
        original, = self.step("team", "--detail")["replies"].values()
        self.assertEqual(original["source"], "host")
        self.assertEqual(original["message"], "  check 41\n")
        self.step("handoff", "--assignment", key, "--session-id", "agent", "--reply-id", original["reply_id"],
                  "--verdict", "accepted")
        self.bridge.handle(dict(stop, turn_id="two", last_assistant_message="late"))
        after = self.step("resume")
        self.assertEqual(len(after["replies"]), 2)
        self.assertEqual(len(after["assignment_progress"][key]["late_reply_ids"]), 1)
        self.assertEqual(after["assignments"][key]["reply"]["reply_id"], original["reply_id"])

    def test_activity_and_session_recovery_require_unique_matches(self):
        key, args = self.proposal()
        self.tool(args)
        name = args["task_name"]
        self.tool(args, {"task_name": name})
        item = {"type": "subAgentActivity", "id": "activity-1", "kind": "started", "agentThreadId": "agent",
                "agentPath": "/root/" + name}
        event = {"method": "item/completed", "params": {"item": item, "threadId": "root"}}
        self.bridge.handle({**event, "params": {"item": item, "threadId": "other"}})
        self.assertEqual(self.step("team")["team"][0]["status"], "prepared")
        self.bridge.handle(event)
        node, = self.step("team")["team"]
        self.assertEqual((node["thread_id"], node["session_id"]), ("agent", name))
        start = {"hook_event_name": "SessionStart", "session_id": "root"}
        self.assertIn(key, self.bridge.handle(start)["hookSpecificOutput"]["additionalContext"])
        self.start("solo")
        options = self.bridge.handle(start)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("choose_work", options)
        self.assertNotIn(key, options)
        self.assertNotIn("instructions", options)
        self.assertEqual(self.bridge.handle(dict(start, session_id="another")), {})

    def test_cli_path_requires_an_authenticated_member_entry_for_thread_correlation(self):
        key, args = self.proposal()
        self.tool(args)
        path = "/root/" + args["task_name"]
        self.tool(args, json.dumps({"task_name": path}))
        self.assertEqual(self.step("team")["team"][0]["launch"]["session_id"], path)
        self.assertEqual(self.step("team")["team"][0]["progress"], "awaiting-thread")
        command = shlex.join(self.members[key]) + " context --wait-bound 15"
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_id": "thread",
                 "session_id": "root", "tool_input": {"command": command}}
        self.bridge.handle(dict(event, session_id="other"))
        self.bridge.handle(dict(event, tool_input={"command": command.replace("--member-key=", "--member-key=bad")}))
        self.assertEqual(self.step("team")["team"][0]["status"], "prepared")
        self.bridge.handle(event)
        node, = self.step("team")["team"]
        self.assertEqual((node["thread_id"], node["session_id"]), ("thread", path))

    def test_member_entry_can_precede_the_native_result(self):
        key, args = self.proposal()
        self.tool(args)
        command = shlex.join(self.members[key]) + " context --wait-bound 15"
        self.bridge.handle({"hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_id": "thread",
                            "session_id": "root", "tool_input": {"command": command}})
        self.assertEqual(self.step("--as", key, "context", expected=1)["pending"], "bind")
        self.tool(args, {"task_name": "/root/" + args["task_name"]})
        self.assertEqual(self.step("team")["team"][0]["thread_id"], "thread")
        self.assertEqual(self.step("--as", key, "context")["actor"]["id"], key)

    def test_stop_for_an_unbound_cancelled_entry_does_not_create_a_reply(self):
        key, args = self.proposal()
        self.tool(args)
        command = shlex.join(self.members[key]) + " context --wait-bound 15"
        self.bridge.handle({"hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_id": "thread",
                            "session_id": "root", "tool_input": {"command": command}})
        self.step("withdraw", "--assignment", key, "--reason", "cancelled before binding")
        self.bridge.handle({"hook_event_name": "SubagentStop", "agent_id": "thread", "turn_id": "1",
                            "last_assistant_message": "stopping"})
        self.assertFalse(self.step("team", "--detail")["replies"])

    def test_automatic_receipt_respects_the_assignment_stage(self):
        key = self.delegate(bind=False)
        self.step("bind", "--assignment", key, "--session-id", "text", "--thread-id", "thread")
        handoff = self.step("handoff", "--assignment", key, "--session-id", "text", "--summary", "verified",
                            "--verdict", "accepted")
        self.step("--revision", str(handoff["revision"]), "transition", "--architecture", "solo",
                  "--name", "release", "--reason", "signed off", "--request-id", "next")
        self.bridge.handle({"hook_event_name": "SubagentStop", "agent_id": "thread", "turn_id": "1",
                            "last_assistant_message": "finished"})
        reply, = self.step("team", "--stage", "s1", "--detail")["replies"].values()
        self.assertTrue(reply["late"])
        self.assertEqual(reply["stage"], "s1")
