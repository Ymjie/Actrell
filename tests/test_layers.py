"""Imports must follow the layers documented in CLAUDE.md."""

import ast
import unittest
from pathlib import Path

TRELLIS = Path(__file__).resolve().parents[1]
LAYERS = (
    {"core"},
    {"plugins"},
    {"hosts"},
    {"cli"},
)
RANK = {name: rank for rank, group in enumerate(LAYERS) for name in group}
PLUGIN_API = {"plugins", "architectures.receipts"}


def imports(path):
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


def is_host_plugin(path):
    parts = path.relative_to(TRELLIS).parts
    return parts[0] == "hosts" and len(parts) > 2


class Layers(unittest.TestCase):
    def test_core_and_goal_engine_have_no_concrete_plugin_dependencies(self):
        for source in TRELLIS.rglob("*.py"):
            relative = source.relative_to(TRELLIS)
            if relative.parts[0] in ("architectures", "tests", "todo") or is_host_plugin(source):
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
                if relative.parts[0] == "core":
                    self.assertLessEqual({key.split(".")[0] for key in imports(source)}, {"core"})

    def test_every_core_module_is_registered(self):
        found = {path.stem for path in TRELLIS.glob("*.py")} - {"__init__", "__main__"}
        found |= {path.parent.name for path in TRELLIS.glob("*/__init__.py")} - {"tests"}
        self.assertEqual(found, RANK.keys())

    def test_core_imports_point_to_lower_layers(self):
        for path in TRELLIS.rglob("*.py"):
            owner = path.relative_to(TRELLIS).with_suffix("").parts[0]
            if owner not in RANK or is_host_plugin(path):
                continue
            for target in imports(path):
                name = target.partition(".")[0]
                with self.subTest(file=str(path.relative_to(TRELLIS)), target=target):
                    self.assertIn(name, RANK)
                    self.assertTrue(name == owner and path.parent != TRELLIS or RANK[name] < RANK[owner])

    def test_plugins_use_only_the_extension_interface(self):
        self.assertEqual({"core.declarations", "core.storage"}, set(imports(TRELLIS / "plugins/__init__.py")))
        for path in (TRELLIS / "architectures").rglob("*.py"):
            local = ".".join(path.relative_to(TRELLIS).parent.parts)
            for target in imports(path):
                with self.subTest(file=path.name, target=target):
                    self.assertTrue(target in PLUGIN_API or target.startswith(local))
        for path in (TRELLIS / "hosts").glob("*/adapter.py"):
            self.assertEqual([], list(imports(path)))
        for path in (TRELLIS / "hosts").glob("*/scripts/*.py"):
            self.assertLessEqual(set(imports(path)), {"__main__"})


if __name__ == "__main__":
    unittest.main()
