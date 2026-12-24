"""Exercise the Codex hook wire format in a disposable project."""

import json
import shlex
import subprocess
from unittest.mock import patch

from cli_fixture import PACKAGE, PYTHON, ProjectCase
from trellis.cli.project import Project
from trellis.hosts.codex.bridge import Bridge
from trellis.hosts.codex.hooks import configure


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
        self.assertTrue(configure(self.project, "status")["enabled"])
        key, args = self.proposal()
        event = {"hook_event_name": "PreToolUse", "tool_name": "spawn_agent", "tool_input": args,
                 "session_id": "root", "tool_use_id": "tool-1", "cwd": str(self.root)}
        script = hooks["PreToolUse"][1]["hooks"][0]["command"]
        subprocess.run(shlex.split(script), check=True, input=json.dumps(event), text=True, capture_output=True)
        self.assertEqual(self.step("team")["team"][0]["progress"], "awaiting-creation-receipt")
        configure(self.project, "disable")
        self.assertEqual(json.loads(path.read_text()), original)

    def test_correlates_both_halves_and_scopes_injection(self):
        key, args = self.proposal()
        self.proposal("b@1")
        self.assertNotIn(str(self.a), args["message"])
        early = {"hook_event_name": "SubagentStart", "agent_id": "agent"}
        self.assertEqual(self.tool({"message": "ordinary agent"}), {})
        self.assertEqual(self.tool(args, parent="other")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.tool(args)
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
