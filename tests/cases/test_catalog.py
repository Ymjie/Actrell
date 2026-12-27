from tempfile import TemporaryDirectory
from unittest.mock import patch

from actrell import DeclarationError, InvalidRequest, Runtime
from actrell.catalog import Catalog
from actrell.runtime.extension import load

from . import IsolatedHome, review_fixture, write_method

BASIC = {"goal": "交付", "basis": ["交付"]}


class Discovery(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)
        self.catalog = self.runtime.catalog
        self.folder = self.library / "sample"
        self.folder.mkdir(parents=True)
        self.md = self.folder / "ARCHITECTURE.md"
        self.md.write_text("# 交付")

    def test_libraries_are_external_and_qualified(self):
        other = self.home / "team/sample"
        other.mkdir(parents=True)
        (other / "ARCHITECTURE.md").write_text("另一份")
        (self.home / "config.json").write_text(
            '{"libraries":{"team":"team","alias":"./team","broken":"missing","builtin":"team"}}')
        catalog = Catalog()
        listing = catalog.listing()
        self.assertEqual(len(listing["diagnostics"]), 3)
        with self.assertRaises(InvalidRequest) as caught:
            catalog.resolve("sample")
        self.assertEqual(caught.exception.code, "architecture.ambiguous")
        self.assertEqual(catalog.resolve("team/sample").bundle["original"], "另一份")
        self.assertEqual(catalog.resolve("user/sample").bundle["original"], "# 交付")
        self.assertEqual(len([k for k in catalog.scan()[0] if k.startswith("builtin/")]), 1)
        self.assertFalse({"builtin/quorum-vote", "builtin/research-brief"} & catalog.scan()[0].keys())

    def test_unbound_start_does_not_choose_a_package(self):
        with patch.object(self.runtime.catalog, "resolve", side_effect=AssertionError("unexpected package")):
            guide = self.runtime.start()
            self.assertEqual(guide["project"], [])
            with self.assertRaises(InvalidRequest) as caught:
                self.runtime.start(inputs={"task": "example"})
            self.assertEqual(caught.exception.code, "project.binding")
            self.assertEqual(caught.exception.violation["parameters"], guide)
            self.assertFalse((self.runtime.root / ".actrell").exists())
            write_method(self.runtime.root, "流程", {"goal": "检查"})
            self.assertTrue(self.runtime.start("流程", {})["accepted"])

    def test_generation_and_compilation_share_the_authoring_guide(self):
        for entry in (self.runtime.start(), self.runtime.read(ref="architectures"),
                      self.runtime.start("sample"), self.runtime.compile("sample")):
            self.assertIn("ref=authoring", entry["hint"])
        guide = self.runtime.read(ref="authoring")
        self.assertEqual(guide["directory"], str(self.runtime.catalog.project.directory))
        self.assertIn("intelligence", guide["detail"])
        self.assertIn("observe(ctx)", guide["detail"])
        self.assertIn("instance_id", self.runtime.read(ref="protocol")["detail"])
        self.assertIn("@claim", self.runtime.read(ref="participation")["detail"])
        for ref, source in guide["refs"].items():
            self.assertEqual(self.runtime.read(ref=ref)["source"], source)
        self.assertFalse((self.runtime.root / ".actrell").exists())
        with self.assertRaises(InvalidRequest):
            self.runtime.read(name="sample", ref="authoring")
        with self.assertRaises(InvalidRequest):
            self.runtime.read(ref="../runtime/__init__.py")

    def test_discovery_and_conflicts(self):
        self.assertIn("goal", self.runtime.compile("sample")["fields"])
        info = self.catalog.describe("sample")
        version = info["version"]
        for extra in ({"basis": ["猜测"]}, {"gaps": ["无法执行"]}, {"execute": "code"},
                      {"kinds": {"finish": {"role": "missing"}}}):
            with self.assertRaises(InvalidRequest):
                self.runtime.compile("sample", definition={**BASIC, **extra}, version=version)
        key = review_fixture(self.runtime, "sample", BASIC)
        self.runtime.definitions("sample", select=key)
        item = self.runtime.start("sample", {}, version=version)
        self.assertEqual(self.catalog.describe("sample")["definition"], self.runtime.read(item["instance_id"],"definition")["detail"])
        self.md.write_text("# 改写交付")
        self.assertIsNone(self.catalog.describe("sample")["definition"])
        with self.assertRaises(InvalidRequest):
            self.runtime.compile("sample", definition=BASIC, version=version)

    def test_package_snapshot_and_failed_load(self):
        package = self.folder / "architecture"
        package.mkdir()
        with self.assertRaises(DeclarationError):
            self.catalog.describe("sample")
        (package / "__init__.py").write_text("from .limits import evaluate")
        helper = package / "limits.py"
        helper.write_text("def evaluate(ctx): return ['first']")
        source = self.catalog.resolve("sample")
        old, version = source.bundle, source.version
        helper.write_text("def evaluate(ctx): return ['second']")
        self.assertNotEqual(self.catalog.describe("sample")["version"], version)
        with load(old["files"]) as hooks:
            self.assertEqual(hooks.call("evaluate", None), ["first"])
        helper.write_text("def broken(:")
        info = self.runtime.architectures("sample")
        self.runtime.trust("sample", version=info["version"])
        with self.assertRaises(DeclarationError):
            self.runtime.compile("sample", definition=BASIC, version=info["version"], check=True)

    def test_discovery_is_pure_and_revocation_reaches_live_snapshots(self):
        marker = self.home / "executed"
        code = self.folder / "architecture.py"
        code.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef observe(ctx): return {{}}")
        runtime = self.runtime
        runtime.architectures()
        info = runtime.architectures("sample")
        version = info["version"]
        self.assertEqual(info["trust_status"], "required")
        with self.assertRaises(InvalidRequest) as denied:
            runtime.compile("sample", definition=BASIC, version=version)
        self.assertEqual(denied.exception.code, "architecture.trust_required")
        self.assertFalse(marker.exists())
        runtime.trust("sample", version=version)
        key = review_fixture(runtime, "sample", BASIC)
        item = runtime.start("sample", {}, definition_id=key, version=version)
        self.assertTrue(marker.exists())
        self.md.write_text("新版交付")
        self.assertEqual(runtime.architectures("sample")["trust_status"], "required")
        self.md.unlink()
        runtime.read(item["instance_id"])
        marker.unlink()
        runtime.trust("user/sample", version=version, revoke=True)
        for action in (lambda: runtime.read(item["instance_id"]), lambda: runtime.act(item["instance_id"], "finish", {"result":"ok"})):
            with self.assertRaises(InvalidRequest):
                action()
        self.assertFalse(marker.exists())
        with self.assertRaises(InvalidRequest):
            runtime.trust("user/sample", version="0" * 64)
        runtime.trust("user/sample", version=version)
        self.assertFalse(marker.exists())
        runtime.read(item["instance_id"])
        self.assertTrue(marker.exists())
