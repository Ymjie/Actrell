"""One registration supplies the parser, help and catalog permissions."""

import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

from cli_fixture import ProjectCase
from trellis import cli
from trellis.capabilities import Runtime
from trellis.capabilities.architectures import ARCHITECTURE_API
from trellis.catalog import Architecture, Project
from trellis.cli.rendering import render_result
from trellis.kernel import Access, ActionSpec, Capability, DeclarationError, Field, Registry


class SchemaCommands(ProjectCase):
    def test_rendering_preserves_runtime_fields(self):
        task = {"missing": {"publish": ["sources"]}}
        rendered = render_result(task, self.root, "python3")
        self.assertEqual(rendered["missing"]["publish"], ["source"])
        self.assertEqual(task, {"missing": {"publish": ["sources"]}})

        issued = {"work_id": "w-example", "assignment": {"assignment_id": "a"}, "member_key": "test-key"}
        entry = render_result(issued, self.root, "python3")
        self.assertEqual(entry["member_entry"][0], "python3")
        self.assertEqual(entry["member_entry"][-1], "--member-key=test-key")
        self.assertNotIn("member_key", entry)
        self.assertEqual(issued["member_key"], "test-key")
        self.assertNotIn("member_entry", issued)

    def test_additional_capability_controls_help_arguments_and_permissions(self):
        action = ActionSpec("write", None, {
            "label": Field(required=True, positional=True),
            "weights": Field("int", repeat=True, item_name="weight", description="relative weight"),
            "color": Field(choices=("red", "blue")),
            "visible": Field("flag", default=False),
            "brief": Field("flag", default=True),
            "detail": Field(),
            "check": Field("json"),
        }, description="record an observation")
        installed = Registry(Capability("sample", actions={
            "sample:record": action,
            "sample:lookup": ActionSpec("read", None, {}),
            "sample:internal": ActionSpec("write", None, {}, access=Access(internal=True)),
        }, grants={"sample-grant": Access()}), namespace="custom")
        model = self.root / "models/sample"
        model.mkdir(parents=True)
        self.configure(architectures="models")
        project = Project(self.root)
        config = {"schema_version": 1, "architecture_api": ARCHITECTURE_API, "title": "Sample"}
        with patch("trellis.capabilities.runtime.REGISTRY", installed):
            self.assertEqual(set(Runtime.action_schemas()), {"sample:record", "sample:lookup"})
            self.assertEqual(Runtime.permissions(), {"sample:record", "sample-grant"})
            self.assertIn("custom:inspect", Runtime.permissions(["inspect"]))
            parser = cli.parser()
            self.assertEqual(parser.parse_args(["custom", "inspect"]).name, "inspect")
            help_text = io.StringIO()
            with redirect_stdout(help_text), self.assertRaises(SystemExit) as exit_status:
                parser.parse_args(["sample", "record", "--help"])
            self.assertEqual(exit_status.exception.code, 0)
            for fragment in (action.description, "relative weight", "--weight", "{red,blue}", "--param.check"):
                self.assertIn(fragment, help_text.getvalue())
            args = parser.parse_args(["sample", "record", "first", "--visible", "--no-brief", "--detail", "full",
                                      "--weight", "2", "--weight", "3",
                                      "--param.check", "-", "--check", "--request-id", "r1"])
            self.assertEqual(args.action_name, "sample:record")
            self.assertTrue(args.check)
            with patch("sys.stdin", io.StringIO('["a"]')):
                self.assertEqual(cli.work_item.parameters(args), {
                    "label": "first", "visible": True, "brief": False, "detail": "full",
                    "weights": [2, 3], "check": ["a"],
                })
            config["permissions"] = {"main": ["sample:record", "sample-grant"]}
            manifest = model / "architecture.json"
            manifest.write_text(json.dumps(config))
            self.assertEqual(Architecture("sample", project=project).permissions, config["permissions"])
            config["permissions"]["main"].append("sample:internal")
            manifest.write_text(json.dumps(config))
            with self.assertRaisesRegex(DeclarationError, "unknown permissions"):
                Architecture("sample", project=project)
