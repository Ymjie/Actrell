from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from . import IsolatedHome
from actrell import DeclarationError, InvalidRequest
from actrell.catalog import Catalog
from actrell.kernel.constraints import constraints


BASIC = {"goal": "交付", "basis": ["交付"], "rules": ["核实"], "open": True,
         "kinds": {"finish": {}}, "completion": {"final": "finish"}}


class Discovery(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.catalog = Catalog(Path(tmp.name))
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
        catalog = Catalog(self.home / "project")
        listing = catalog.listing()
        self.assertEqual(len(listing["diagnostics"]), 3)
        with self.assertRaises(InvalidRequest) as caught:
            catalog.resolve("sample")
        self.assertEqual(caught.exception.code, "architecture.ambiguous")
        self.assertEqual(catalog.resolve("team/sample").bundle["original"], "另一份")
        self.assertEqual(catalog.resolve("user/sample").bundle["original"], "# 交付")
        self.assertEqual(catalog.resolve("research-brief").qualified_name, "builtin/research-brief")

    def test_discovery_and_conflicts(self):
        info = self.catalog.describe("sample")
        version = info["version"]
        self.assertIn("roles", info["extraction"])
        for extra in ({"basis": ["猜测"]}, {"gaps": ["无法执行"]}, {"execute": "code"},
                      {"kinds": {"finish": {"role": "missing"}}}):
            with self.assertRaises(InvalidRequest):
                self.catalog.prepare("sample", {**BASIC, **extra}, version)
        definition = self.catalog.prepare("sample", BASIC, version)["definition"]
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda _: self.catalog.publish(version, definition), range(12)))
        self.assertEqual(self.catalog.describe("sample")["definition"], definition)
        with self.assertRaises(InvalidRequest):
            self.catalog.prepare("sample", {**BASIC, "goal": "other"}, version)
        self.md.write_text("# 改写交付")
        self.assertIsNone(self.catalog.describe("sample")["definition"])
        with self.assertRaises(InvalidRequest):
            self.catalog.prepare("sample", BASIC, version)

    def test_package_snapshot_and_failed_load(self):
        package = self.folder / "constraints"
        package.mkdir()
        with self.assertRaises(DeclarationError):
            self.catalog.describe("sample")
        (package / "__init__.py").write_text("from .limits import check_completion")
        helper = package / "limits.py"
        helper.write_text("def check_completion(ctx): return ['first']")
        old, version, _, _ = self.catalog.load("sample")
        helper.write_text("def check_completion(ctx): return ['second']")
        self.assertNotEqual(self.catalog.describe("sample")["version"], version)
        with constraints(old["files"]) as hooks:
            self.assertEqual(hooks.call("check_completion", {}), ["first"])
        helper.write_text("def broken(:")
        with self.assertRaises(DeclarationError):
            self.catalog.describe("sample")
