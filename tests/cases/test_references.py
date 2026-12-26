import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.render_references import NOTES, SKILL, pages
from actrell import Runtime
from actrell.composition import atoms


class ReferenceTests(unittest.TestCase):
    def test_shipped_apis_match_discovery(self):
        for path, generated in pages():
            with self.subTest(path=path):
                content = path.read_text(encoding="utf-8")
                header, marker, notes = content.partition(NOTES)
                if marker:
                    self.assertTrue(notes.strip())
                    self.assertEqual(header + marker + "\n", generated)
                else:
                    self.assertEqual(content, generated)

    def test_generic_guides_are_independent_of_the_catalog(self):
        with TemporaryDirectory() as root:
            entries = atoms() + Runtime(root).architectures()
        guides = [SKILL / "SKILL.md", SKILL.parent / "README.md", SKILL.parent / "AGENTS.md"]
        guides.extend(SKILL / "references" / name for name in ("authoring.md", "composition.md", "testing.md"))
        for guide in guides:
            content = guide.read_text(encoding="utf-8")
            for entry in entries:
                name = re.escape(entry["name"]).replace(r"\-", "[-_]")
                with self.subTest(guide=guide, name=entry["name"]):
                    self.assertNotRegex(content, rf"(?<![a-zA-Z0-9_]){name}(?![a-zA-Z0-9_])")

    def test_links_and_skill_boundary(self):
        root = SKILL.parent
        docs = [root / "README.md", root / "AGENTS.md", *(root / "docs").rglob("*.md")]
        for page in [*docs, *SKILL.rglob("*.md")]:
            content = page.read_text(encoding="utf-8")
            for link in re.findall(r"\]\(([^)]+)\)", content):
                if "://" in link:
                    continue
                path, _, anchor = link.partition("#")
                target = (page.parent / path).resolve() if path else page
                with self.subTest(page=page, link=link):
                    self.assertTrue(target.exists(), target)
                    if page.is_relative_to(SKILL):
                        self.assertTrue(target.is_relative_to(SKILL))
                    if anchor:
                        headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                        self.assertIn(anchor, [h.lower().replace(" ", "-") for h in headings])


class ExampleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "trial"
        self.modules = self.project / "actrell_architectures"
        self.modules.mkdir(parents=True)
        self.skill = self.root / "installed" / "actrell"
        shutil.copytree(SKILL, self.skill, ignore=shutil.ignore_patterns("__pycache__"))

    def blocks(self, page, language="python"):
        text = (self.skill / "references" / page).read_text(encoding="utf-8")
        return re.findall(rf"^```{language}\n(.*?)^```$", text, re.M | re.S)

    def run_python(self, code):
        script = self.project / "example.py"
        script.write_text(code, encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", script], cwd=self.project, text=True,
                              env=dict(os.environ, PYTHONPATH=str(self.skill.parent)), capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.strip()

    def test_counter_and_project_template(self):
        counter, observations, exercise = self.blocks("authoring.md")
        (self.modules / "counter.py").write_text(counter, encoding="utf-8")
        self.run_python(exercise)
        (self.modules / "observations.py").write_text(observations, encoding="utf-8")
        self.run_python("""
from actrell import Runtime
from actrell_architectures import observations
runtime = Runtime(".")
runtime.register(observations)
item = runtime.activate("observations", {"goal": "测试"})
for kind, data in [("observe", {"note": "ok"}), ("select", {"source": "R1"})]:
    item.propose({"kind": kind, "objective": kind})
    item.advance()
    item.submit(item.claim()["works"][0]["claim"], data)
assert item.advance()["result"] == {"ref": "R1"}
""")
        pair, = self.blocks("composition.md")
        (self.modules / "pair.py").write_text(pair, encoding="utf-8")
        template, = self.blocks("testing.md")
        self.run_python(template)

    def test_release_and_registration_in_separate_project(self):
        verification, release, exercise = self.blocks("examples/full-stack-release-approval.md")
        (self.modules / "verification.py").write_text(verification, encoding="utf-8")
        (self.modules / "release.py").write_text(release, encoding="utf-8")
        self.assertTrue(self.run_python(exercise).endswith("package@2 published"))
        target = self.root / "target"
        shutil.copytree(self.modules, target / self.modules.name)
        config = target / ".actrell/config.json"
        config.parent.mkdir()
        config.write_text(json.dumps({"architectures": {"modules": ["actrell_architectures.release"]}}))

        def cli(*args):
            result = subprocess.check_output([sys.executable, "-B", self.skill / "__main__.py",
                                              "--project", target, *args], cwd=self.root)
            return json.loads(result)

        self.assertEqual(cli("instances"), [])
        params = json.dumps({"reviewers": ["A"], "artifact": "pkg", "source": "src"})
        key = cli("activate", "release-approval", params)["instance_id"]
        proofs = {"content_proof": "scan", "delivery_proof": "receipt"}
        for form, params in [("send", {}), ("vote", {"person": "A", "agree": True}), ("release", proofs)]:
            cli("advance", key)
            token = cli("claim", key)["works"][0]["claim"]
            cli("submit", key, token, json.dumps(params), "--form", form, "--request-id", form)
        self.assertTrue(cli("advance", key)["completed"])
        snapshot = cli("context", key)
        self.assertEqual(snapshot["revision"], 11)
        self.assertEqual(snapshot["context"]["stage"], "published")
