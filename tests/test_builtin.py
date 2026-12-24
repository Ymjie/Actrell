"""End-to-end contracts of the bundled API 5 architectures."""

from unittest.mock import patch

from cli_fixture import ProjectCase


class Builtin(ProjectCase):
    def setUp(self):
        super().setUp()
        self.configure(architectures="empty", default_architecture="solo")

    def test_static_solo_never_loads_a_driver_or_projects_facts(self):
        with (
            patch("trellis.core.policy.kernel_view", side_effect=AssertionError),
            patch("trellis.cli.drivers.load_driver", side_effect=AssertionError),
        ):
            self.assertEqual(self.start("solo")["acceptance"], ["merge"])
            self.assertNotIn("delegate", self.step("context", "--brief")["actions"])
            self.sources()
            self.publish_batch(["one", "two", "three", "four"])
            self.assertFalse(self.step("finish", "--check", "--deliver", "one@1", expected=1)["ready"])
            self.evidence("one@1")
            self.assertEqual(self.step("finish", "--deliver", "one@1")["status"], "complete")
            self.assertEqual(self.start("solo", "--criterion", "explicit")["acceptance"], ["explicit"])
