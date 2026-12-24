"""Check dependencies between the kernel, architectures, host adapters and CLI."""

import ast
import re
import unittest
from graphlib import TopologicalSorter
from pathlib import Path

TRELLIS = Path(__file__).resolve().parents[1]
RANK = {"kernel": 0, "capabilities": 1, "catalog": 2, "presentation": 2, "hosts": 3, "cli": 4}


def imports(path, *, local_catalog=False, include_type_hints=False):
    """Yield absolute trellis module names. Type-only imports create no runtime dependency."""
    package = path.relative_to(TRELLIS).parent.parts
    pending = [ast.parse(path.read_text(encoding="utf-8"))]
    while pending:
        node = pending.pop()
        if (not include_type_hints and isinstance(node, ast.If) and isinstance(node.test, ast.Name)
                and node.test.id == "TYPE_CHECKING"):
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
    def test_host_skills_only_describe_host_integration(self):
        architectures = {path.parent.name for path in (TRELLIS / "architectures").glob("*/architecture.json")}
        terms = architectures | {
            "activate", "transition", "delivery", "delivery_issues", "deliver", "evidence", "artifacts",
            "publish", "publish_commands", "provenance", "handoff", "delegate", "delegation", "withdraw",
            "team", "bind", "receive", "finish", "reviewer", "original-first", "independent-review",
        }
        forbidden = r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, sorted(terms))) + r")(?![a-z0-9])"
        for path in (TRELLIS / "hosts").glob("*/SKILL.md"):
            with self.subTest(file=path.parent.name):
                source = path.read_text().casefold()
                self.assertNotRegex(source, forbidden)
                self.assertNotRegex(source, r"--[a-z]|native[:-]|coord:|委派|复核|签收|交付|交接|验收|成果|工作项")

    def test_architectures_are_transport_independent(self):
        for path in (TRELLIS / "architectures").rglob("*"):
            if path.suffix in (".md", ".py", ".json"):
                with self.subTest(file=path.relative_to(TRELLIS)):
                    source = path.read_text()
                    self.assertNotRegex(source, r"--[a-z]")
                    self.assertNotRegex(source, r"\b(?:thread_id|turn_id|session_id)\b")

    def test_kernel_vocabulary(self):
        files = list((TRELLIS / "kernel").rglob("*.py"))
        self.assertTrue(files)
        forbidden = ("delivery", "evidence", "provenance", "delegate", "handoff", "receipt",
                     "late-reply", "native:", "verdict", "accepted")
        for path in files:
            source = path.read_text().casefold()
            with self.subTest(file=path.name):
                for word in forbidden:
                    self.assertNotIn(word, source)

    def test_kernel_import_dag(self):
        files = {".".join(path.relative_to(TRELLIS).with_suffix("").parts).removesuffix(".__init__"): path
                 for path in (TRELLIS / "kernel").rglob("*.py")}
        graph = TopologicalSorter()
        for module, path in files.items():
            tree = ast.parse(path.read_text())
            dependencies = set(imports(path, include_type_hints=True))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    self.assertIn(node, tree.body, f"nested import in {module}:{node.lineno}")
                if isinstance(node, ast.Call):
                    name = ast.unparse(node.func).split(".")[-1]
                    self.assertNotIn(name, ("__import__", "import_module"), f"dynamic import in {module}")
                if isinstance(node, ast.ImportFrom) and (node.module is None or node.module == "trellis.kernel"):
                    for alias in node.names:
                        target = "kernel." + alias.name
                        if target in files:
                            dependencies.add(target)
            self.assertLessEqual(dependencies, files.keys(), module)
            graph.add(module, *dependencies)
        self.assertEqual(set(graph.static_order()), files.keys())

    def test_kernel_complexity(self):
        def depth(node):
            current = isinstance(node, (ast.If, ast.For, ast.While, ast.With, ast.Try, ast.Match,
                                        ast.AsyncFor, ast.AsyncWith, ast.TryStar))
            return int(current) + max((depth(child) for child in ast.iter_child_nodes(node)), default=0)

        for path in (TRELLIS / "kernel").rglob("*.py"):
            source = path.read_text()
            self.assertLessEqual(len(source.splitlines()), 200, path.name)
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    with self.subTest(file=path.name, function=node.name):
                        self.assertLessEqual(node.end_lineno - node.lineno + 1, 40)
                        self.assertLessEqual(depth(node), 3)

    def test_public_boundaries(self):
        public = {
            "kernel": {"API_VERSION", "CatalogError", "identifier", "names", "parse_json", "parse_object", "read_json", "resource"},
            "capabilities": {"Request", "Runtime", "declared_uses", "structured_output"},
            "capabilities.architectures": {"ARCHITECTURE_API", "Driver"},
        }
        for layer in ("hosts", "catalog"):
            for path in (TRELLIS / layer).rglob("*.py"):
                with self.subTest(file=path.relative_to(TRELLIS)):
                    for name in imports(path, include_type_hints=True):
                        self.assertNotEqual(name.partition(".")[0], "cli")
                        if name.partition(".")[0] in ("kernel", "capabilities"):
                            self.assertIn(name, public)
                    for node in ast.walk(ast.parse(path.read_text())):
                        if isinstance(node, ast.ImportFrom) and node.module:
                            module = node.module.removeprefix("trellis.")
                            if module in public:
                                self.assertLessEqual({alias.name for alias in node.names}, public[module])
                    if path.name in ("adapter.py", "bridge.py"):
                        self.assertNotRegex(path.read_text(), r"--[a-z]")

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

    def test_every_package_is_registered(self):
        found = {path.stem for path in TRELLIS.glob("*.py")} - {"__init__", "__main__"}
        found |= {path.parent.name for path in TRELLIS.glob("*/__init__.py")} - {"tests"}
        self.assertEqual(found, RANK.keys())

    def test_imports_point_to_lower_layers(self):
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
        self.assertLessEqual(set(imports(TRELLIS / "capabilities/architectures.py")),
                             {"kernel.contracts", "capabilities.evidence.selection"})
        for catalog in ("architectures", "tests/catalog", "tests/scenarios"):
            for path in (TRELLIS / catalog).rglob("*.py"):
                with self.subTest(file=str(path.relative_to(TRELLIS))):
                    self.assertLessEqual(set(imports(path, local_catalog=True)), {"capabilities.architectures"})

    def test_cli_uses_only_public_requests_and_declarations(self):
        allowed = {
            "capabilities": {"Actor", "ExecutionOptions", "Request", "Runtime", "context_changes"},
            "capabilities.architectures": {"ARCHITECTURE_API"},
            "kernel": {"API_VERSION", "parse_json", "parse_object"},
        }
        for path in (TRELLIS / "cli").rglob("*.py"):
            with self.subTest(source=path.name):
                for target in imports(path):
                    if target.partition(".")[0] in ("capabilities", "kernel"):
                        self.assertIn(target, allowed)
                for node in ast.walk(ast.parse(path.read_text())):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        module = node.module.removeprefix("trellis.")
                        if module in allowed:
                            self.assertLessEqual({alias.name for alias in node.names}, allowed[module])

    def test_kernel_has_no_command_line_syntax(self):
        for path in (TRELLIS / "kernel").rglob("*.py"):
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
