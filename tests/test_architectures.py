"""Project discovery, architecture selection and work settings."""

import json

from cli_fixture import ProjectCase
from trellis import Actor, ExecutionOptions, Project, Request, Runtime
from trellis.hosts import Host
from trellis.hosts.codex.bridge import Bridge


class Architectures(ProjectCase):
    def test_context_summarizes_interfaces_by_group(self):
        task = self.start("solo")
        self.assertNotIn("actions", task)
        self.assertNotIn("blocked", task)
        self.assertIn("验收", task["groups"])
        self.assertIn("finish", self.step("help", "验收")["interfaces"])
        state = json.loads((self.directory / "work.json").read_text())["state"]
        self.assertTrue({"assignments", "replies"}.isdisjoint(state))
        self.assertEqual(self.step("help", "resume")["params"], {})
        self.assertNotIn("receipt", self.step("help", "evidence")["params"])

    def test_work_item_keeps_one_architecture(self):
        first = self.start("solo")
        self.evidence()
        self.step("finish")
        second = self.start("shared-work")
        self.assertNotEqual(first["work_id"], second["work_id"])
        self.assertNotIn("current_stage", second)
        self.assertNotIn("stages", self.step("status", "--detail"))
        self.assertEqual(self.call("--work", first["work_id"], "status")["status"], "complete")
        self.step("transition", "--architecture", "solo", expected=2)
        self.step("context", "--stage", "s1", expected=2)
        self.call("activate", "--outcome", "test", "--stage-require", "workspace", expected=2)

    def test_discovery_describes_the_builtin_architectures(self):
        names = self.call("architectures")
        self.assertEqual(names, ["delegated-work", "shared-work", "solo", "vote"])
        discovery = self.call("discover")
        self.assertEqual(discovery, self.call("discover", "--brief"))
        self.assertCountEqual(discovery["architectures"], names)
        self.assertTrue(all(spec["summary"] for spec in discovery["architectures"].values()))
        self.assertIn("delegation", discovery["allowed"])
        self.assertNotIn("trellis_api", discovery)
        detail = self.call("discover", "--detail")
        self.assertEqual(detail["trellis_api"], 4)
        models = detail["architectures"]
        self.assertEqual(models["solo"]["roles"], [])
        self.assertCountEqual(models["delegated-work"]["roles"], ["member", "reviewer"])
        self.assertIn("workspace", models["shared-work"]["features"])
        self.assertEqual(models["shared-work"]["required_features"], ["delegation"])

    def test_independent_vote_architecture_exposes_python_and_cli_interfaces(self):
        created = self.call("activate", "--architecture", "vote", "--outcome", "choose",
                            "--choice", "yes", "--choice", "no", "--quorum", "2")
        self.work_id = created["work_id"]
        self.directory = self.root / ".trellis/work" / self.work_id
        self.assertEqual(created["architecture"]["id"], "vote")
        project = Project(self.root)
        self.assertEqual(Bridge(project).recover(self.work_id)["choices"], ["yes", "no"])
        state = json.loads((self.directory / "work.json").read_text())["state"]
        self.assertEqual(state, {"choices": ["yes", "no"], "quorum": 2, "votes": {}})
        actor = Actor(Host("codex", project).environment)
        handle = Runtime(project).open(self.work_id, actor=actor)
        help_result = handle.describe("cast")
        self.assertEqual(help_result["params"]["choice"]["choices"], ["yes", "no"])
        self.assertEqual(help_result["group"], "投票")
        self.assertEqual(self.step("help", "cast")["params"]["choice"]["choices"], ["yes", "no"])
        self.assertIn("--choice yes", help_result["examples"][0])

        request = Request("cast", {"voter": "alice", "choice": "yes"})
        first = handle.execute(request, options=ExecutionOptions(request_id="vote-alice"))
        replay = handle.execute(request, options=ExecutionOptions(request_id="vote-alice"))
        self.assertTrue(replay["reused"])
        self.assertEqual(replay["committed_revision"], first["revision"])
        self.assertIn("quorum", self.step("close", "too soon", expected=2))
        self.step("cast", "--voter", "bob", "--choice", "no")
        self.assertEqual(self.step("tally")["counts"], {"yes": 1, "no": 1})
        self.assertTrue(self.step("close", "quorum reached")["closed"])
        self.assertCountEqual(handle.describe()["actions"], ["context", "tally", "help"])
        self.assertCountEqual(self.step("help", "投票")["interfaces"], ["context", "tally"])
        self.assertIn("complete", self.step("help", "cast", expected=2))
        self.assertTrue(self.step("tally")["closed"])
        self.assertTrue(handle.execute(request, options=ExecutionOptions(request_id="vote-alice"))["reused"])
        self.step("cast", "--voter", "alice", "--choice", "no", expected=2)

    def test_selection_uses_host_and_project_limits(self):
        self.call("activate", "--outcome", "review", "--architecture", "solo", "--require", "independent-review", expected=2)
        self.configure(default_architecture="delegated-work", hosts={"codex": {"available": ["offline"]}})
        discovery = self.call("discover")["architectures"]
        for name in ("shared-work", "delegated-work"):
            self.assertEqual(discovery[name]["missing"], ["delegation"])
            self.call("activate", "--outcome", "review", "--architecture", name, expected=2)
        self.call("activate", "--outcome", "review", "--require", "workspace", expected=2)
        self.call("activate", "--outcome", "review", "--require", "independent-review", expected=2)
        self.assertEqual(self.start()["architecture"]["id"], "solo")
        self.configure(default_architecture="delegated-work")
        result = self.call("activate", "--outcome", "review", "--require", "workspace")
        self.assertEqual(result["architecture"]["id"], "shared-work")
        self.assertEqual(result["architecture"]["chosen_by"], "installed")

    def test_work_keeps_its_settings_and_uses_current_host_limits(self):
        self.configure(settings={"shared-work": {"max_members": 2}})
        initial = self.start()
        self.assertEqual(initial["architecture"]["chosen_by"], "project")
        self.configure(hosts={"codex": {"available": ["offline"]}})
        limited = self.step("context")
        self.assertFalse(limited["delegation"]["allowed"])
        self.assertIn("delegation", limited["delegation"]["reason"])
        self.assertIn("unavailable feature", self.step("help", "delegate", expected=2))
        self.assertNotIn("next", limited["guidance"])
        self.configure(default_architecture="solo", settings={"shared-work": {"max_members": 1}})
        current = self.step("context")
        self.assertEqual(current["architecture"], initial["architecture"])
        self.assertEqual(current["delegation"]["max_members"], 2)
        self.assertIn("delegate", self.step("help", "协作")["interfaces"])
        self.handoff(self.delegate())
        self.assertEqual(self.start()["architecture"]["id"], "solo")
