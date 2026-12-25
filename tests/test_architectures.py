"""Project discovery, architecture selection and work settings."""

from unittest.mock import patch

from cli_fixture import ProjectCase

from trellis.architectures import solo


class Architectures(ProjectCase):
    def test_context_only_exposes_configured_workflow_inputs(self):
        with patch.dict(solo.permissions, main=("decide",)):
            task = self.start("solo")
            self.assertEqual(task["actions"], ["decide"])
            self.assertNotIn("acceptance", task)
            self.assertNotIn("delivery_dir", task)
            self.assertNotIn("expected", task)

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
        self.assertEqual(names, ["delegated-work", "shared-work", "solo"])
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
        self.assertIn("delegate", limited["blocked"])
        self.assertNotIn("next", limited["guidance"])
        self.configure(default_architecture="solo", settings={"shared-work": {"max_members": 1}})
        current = self.step("context")
        self.assertEqual(current["architecture"], initial["architecture"])
        self.assertEqual(current["delegation"]["max_members"], 2)
        self.assertIn("delegate", current["actions"])
        self.handoff(self.delegate())
        self.assertEqual(self.start()["architecture"]["id"], "solo")
