"""Check dependencies between the kernel, architectures, host adapters and CLI."""

import ast
import unittest
from pathlib import Path

TRELLIS = Path(__file__).resolve().parents[1]
RANK = {"core": 0, "catalog": 1, "hosts": 2, "cli": 3}


def imports(path, *, local_catalog=False):
    """Yield absolute trellis module names. Type-only imports create no runtime dependency."""
    package = path.relative_to(TRELLIS).parent.parts
    pending = [ast.parse(path.read_text(encoding="utf-8"))]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            pending.extend(node.orelse)
            continue
        pending.extend(ast.iter_child_nodes(node))
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.partition(".")[0] == "trellis":
                    yield alias.name.partition(".")[2]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if local_catalog and node.level <= len(package):
                    continue
                base = package[: len(package) - node.level + 1]
            elif node.module.partition(".")[0] == "trellis":
                base = ()
            else:
                continue
            module = node.module or ""
            if not node.level:
                module = module.partition(".")[2]
            prefix = [*base, *filter(None, module.split("."))]
            if prefix:
                yield ".".join(prefix)
            else:
                yield from (alias.name for alias in node.names if alias.name != "__version__")


def is_host_adapter(path):
    parts = path.relative_to(TRELLIS).parts
    return parts[0] == "hosts" and len(parts) > 2


class Layers(unittest.TestCase):
    def test_work_item_engine_is_independent_of_architectures_and_hosts(self):
        for source in TRELLIS.rglob("*.py"):
            relative = source.relative_to(TRELLIS)
            if relative.parts[0] in ("architectures", "tests", "todo") or is_host_adapter(source):
                continue
            with self.subTest(source=str(relative)):
                text = source.read_text().casefold()
                for value in (
                    "codex",
                    "solo",
                    "shared-work",
                    "delegated-work",
                    "independent-review",
                    "reviewer",
                    "original-first",
                    "collaboration__",
                    "goals__",
                ):
                    self.assertNotIn(value, text)

    def test_every_core_module_is_registered(self):
        found = {path.stem for path in TRELLIS.glob("*.py")} - {"__init__", "__main__"}
        found |= {path.parent.name for path in TRELLIS.glob("*/__init__.py")} - {"tests"}
        self.assertEqual(found, RANK.keys())

    def test_core_imports_point_to_lower_layers(self):
        for path in TRELLIS.rglob("*.py"):
            owner = path.relative_to(TRELLIS).with_suffix("").parts[0]
            if owner not in RANK or is_host_adapter(path):
                continue
            for target in imports(path):
                name = target.partition(".")[0]
                with self.subTest(file=str(path.relative_to(TRELLIS)), target=target):
                    self.assertIn(name, RANK)
                    self.assertTrue(name == owner and path.parent != TRELLIS or RANK[name] < RANK[owner])

    def test_architectures_use_only_the_public_kernel_interface(self):
        self.assertEqual([], list(imports(TRELLIS / "core/architectures.py")))
        for catalog in ("architectures", "tests/catalog", "tests/scenarios"):
            for path in (TRELLIS / catalog).rglob("*.py"):
                with self.subTest(file=str(path.relative_to(TRELLIS))):
                    self.assertLessEqual(set(imports(path, local_catalog=True)), {"core.architectures"})

    def test_cli_uses_only_public_requests_and_declarations(self):
        allowed = {
            "core": {"Actor", "ExecutionOptions", "Request", "Runtime", "context_changes"},
            "core.architectures": {"ARCHITECTURE_API"},
            "core.declarations": {"API_VERSION", "parse_json", "parse_object"},
        }
        for path in (TRELLIS / "cli").rglob("*.py"):
            with self.subTest(source=path.name):
                for target in imports(path):
                    if target.partition(".")[0] == "core":
                        self.assertIn(target, allowed)
                for node in ast.walk(ast.parse(path.read_text())):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        module = node.module.removeprefix("trellis.")
                        if module in allowed:
                            self.assertLessEqual({alias.name for alias in node.names}, allowed[module])

    def test_kernel_has_no_command_line_syntax(self):
        for path in (TRELLIS / "core").rglob("*.py"):
            with self.subTest(source=path.name):
                source = path.read_text()
                self.assertNotIn("argparse", source)
                self.assertNotIn("sys.argv", source)
                self.assertNotIn("sys.stdin", source)
                self.assertNotRegex(source, r"--[a-z]")

    def test_host_adapters_use_only_the_entry_point(self):
        for path in (TRELLIS / "hosts").glob("*/adapter.py"):
            self.assertEqual([], list(imports(path)))
        for path in (TRELLIS / "hosts").glob("*/scripts/*.py"):
            self.assertLessEqual(set(imports(path)), {"__main__"})


if __name__ == "__main__":
    unittest.main()
