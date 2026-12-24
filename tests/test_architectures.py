import json
import sys

from cli_fixture import CORE, PACKAGE, ProjectCase


class Architectures(ProjectCase):
    def test_only_static_architectures_are_installed(self):
        self.assertEqual(self.call("architectures"), ["delegated-work", "shared-work", "solo"])
        self.configure(architectures="external")
        self.assertIn("remove architectures", self.call("discover", expected=2))

    def test_selection_uses_host_and_project_limits(self):
        self.configure(default_architecture="delegated-work", hosts={"codex": {"available": ["offline"]}})
        self.assertEqual(self.call("discover")["architectures"]["delegated-work"]["missing"], ["delegation"])
        result = self.call("activate", "--outcome", "review", "--require", "workspace")
        self.assertEqual(result["architecture"]["id"], "shared-work")
        self.call("activate", "--outcome", "review", "--require", "independent-review", expected=2)

    def test_discovery_and_work_item_views(self):
        discovery = self.call("discover")
        self.assertEqual(discovery, self.call("discover", "--brief"))
        self.assertNotIn("trellis_api", discovery)
        detail = self.call("discover", "--detail")
        self.assertEqual(detail["trellis_api"], 4)
        self.assertNotIn("architecture_api", detail)
        self.assertEqual(set(discovery["architectures"]), set(self.call("architectures")))
        self.assertTrue(all(spec["summary"] for spec in discovery["architectures"].values()))
        self.assertIn("delegation", discovery["allowed"])
        self.start("delegated-work")
        self.sources()
        who = self.delegate("--input", "a@1", "--output-dir", "part")
        self.publish("table", ("a@1",), actor=who)
        self.handoff(who, "table@1")
        brief = self.step("artifacts", "--ref", "table@1")["artifacts"]["table@1"]
        self.assertEqual(brief, {"actor": who, "sources": ["a@1"], "stale": False, "accepted": True})
        self.assertIn("path", self.step("artifacts", "--detail", "--ref", "table@1")["artifacts"]["table@1"])
        self.evidence("table@1")
        summary = self.step("status")
        detail = self.step("status", "--detail")
        self.assertEqual(summary["revision"], detail["revision"])
        self.assertNotIn("evidence", summary)
        self.assertTrue(detail["evidence"])

    def test_architecture_snapshot_and_host_capability_ceiling(self):
        self.configure(hosts={"codex": {"available": ["offline", "local-files"]}})
        self.call("activate", "--outcome", "x", "--architecture", "delegated-work", expected=2)
        self.start()
        self.configure(default_architecture="solo")
        self.assertEqual(self.step("status")["architecture"], "shared-work")
        self.assertIn("delegate", self.step("context")["actions"])
        changed = self.step("transition", "--name", "signoff", "--architecture", "delegated-work", "--reason", "sign", "--check")
        self.assertTrue(changed["ready"])
        self.call(
            "activate", "--outcome", "x", "--architecture", "solo", "--require", "independent-review", expected=2
        )

    def test_codex_entry_from_project_skill(self):
        skill = self.root / ".agents/skills/trellis"
        skill.parent.mkdir(parents=True)
        skill.symlink_to(PACKAGE / "hosts/codex", target_is_directory=True)
        script = skill / "scripts/trellis"
        entry = [str(script), "--project", str(self.root)]
        self.assertEqual(self.call("discover", entry=entry)["host"], "codex")
        self.call("discover", "junk", entry=entry, expected=2)

        redirected = self.call("--project", str(self.root), "--host", "codex", "discover", entry=CORE, expected=2)
        self.assertIn(f"use the codex adapter script: {script.resolve()}", redirected)
        self.assertNotIn("trellis.hosts.codex.adapter", sys.modules)

    def test_incompatible_work_items_are_never_written(self):
        self.start("solo")
        f = self.directory / "work.json"
        data = json.loads(f.read_text())
        data["schema_version"] = 5
        f.write_text(json.dumps(data))
        before = f.read_bytes()
        self.assertIn("expected schema_version 6", self.step("decide", "wrong", expected=2))
        self.assertEqual(before, f.read_bytes())
