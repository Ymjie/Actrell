"""Exercise architecture loading, kernel contracts and host integration."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from cli_fixture import CORE, PACKAGE, PYTHON, ProjectCase


class Architectures(ProjectCase):
    def install(self, *, host="codex"):
        package = self.root / "trellis"
        (package / "hosts").mkdir(parents=True)
        for name in ("__init__.py", "__main__.py", "hosts/__init__.py"):
            shutil.copyfile(PACKAGE / name, package / name)
        for folder in ("core", "cli"):
            shutil.copytree(PACKAGE / folder, package / folder, ignore=shutil.ignore_patterns("__pycache__"))

        # Import the copy once per project. Member commands still run in fresh
        # interpreters so a previously imported host cannot mask a missing one.
        for name in list(sys.modules):
            if name.partition(".")[0] == "trellis":
                del sys.modules[name]

        if host == "codex":
            shutil.copytree(PACKAGE / "hosts/codex", package / "hosts/codex")
            self.entry = [*PYTHON, str(package / "hosts/codex/scripts/entry.py"), "--project", str(self.root)]
        else:
            self.entry = [*PYTHON, str(package), "--project", str(self.root), "--host", host]
        return package

    def test_architectures_run_from_a_separate_catalog(self):
        self.install()
        outside = self.enterContext(tempfile.TemporaryDirectory(prefix="external catalog "))
        catalog = Path(outside) / "models"
        shutil.copytree(PACKAGE / "architectures", catalog)
        self.configure(architectures=str(catalog))
        installed = {path.parent.name for path in catalog.glob("*/architecture.json")}
        self.assertEqual(set(self.call("architectures")), installed)
        guide = catalog / "shared-work/roles/main.md"
        self.assertEqual(self.start("shared-work")["instructions"], guide.read_text())
        self.step("work", "note", "catalog loaded")
        move = ["transition", "--architecture", "delegated-work", "--name", "implement", "--reason", "assign"]
        preview = self.step(*move, "--check")
        self.step("--revision", str(preview["revision"]), *move, "--request-id", "next")
        history = self.step("work", "--stage", "s1", "list")["work"]
        self.assertEqual(history["events"][0]["text"], "catalog loaded")
        self.evidence()
        self.assertIn("implementation receipt", str(self.step("finish", "--check", expected=1)["gaps"]))
        self.handoff(self.delegate())
        self.assertEqual(self.step("finish")["status"], "complete")

    def test_driver_and_helpers_must_use_the_public_interface(self):
        model = self.root / "models/custom"
        model.mkdir(parents=True)
        self.configure(architectures="models", default_architecture="custom")
        manifest = model / "architecture.json"
        spec = {"schema_version": 1, "title": "Custom", "driver": "driver.py"}
        manifest.write_text(json.dumps({**spec, "architecture_api": 3}))
        self.assertIn("architecture_api 4", self.call("activate", "--outcome", "x", expected=2))
        manifest.write_text(json.dumps({**spec, "architecture_api": 4}))
        driver = model / "driver.py"
        driver.write_text("from trellis.core.state import WorkItem")
        self.assertIn("custom", self.call("discover")["architectures"])
        self.assertIn("only trellis.core.architectures", self.call("activate", "--outcome", "x", expected=2))
        driver.write_text("from ..helper import Implementation")
        (model.parent / "helper.py").write_text("import trellis.cli")
        self.assertIn("only trellis.core.architectures", self.call("activate", "--outcome", "x", expected=2))
        self.assertFalse((self.root / ".trellis/work").exists())

    def test_architecture_closes_optional_tree_and_retains_cleanup(self):
        model = self.root / "models/optional"
        model.mkdir(parents=True)
        self.configure(architectures="models", default_architecture="optional")
        (model / "member.md").write_text("Investigate when useful")
        (model / "architecture.json").write_text(json.dumps({
            "schema_version": 1, "architecture_api": 4, "title": "Optional", "driver": "driver.py",
            "roles": {"member": "member.md"},
            "permissions": {
                "main": ["delegate", "bind", "receive", "control", "manage", "finish", "transition"],
                "member": ["delegate", "bind", "publish"],
            },
        }))
        (model / "driver.py").write_text("""from trellis.core.architectures import Driver

class Implementation(Driver):
    def acceptance(self, *, phase, accepted, deliver, delivery_ids):
        return {'close': {key: 'optional investigation ended' for key, item in self.kernel.assignments.items()
                          if item.status in ('prepared', 'bound') and item.responsibility == 'read back'}}
""")
        self.start("optional")
        parent = self.delegate("--output-dir", "parent")
        child = self.delegate("--output-dir", "child", parent=parent)
        prepared = self.delegate("--output-dir", "unbound", bind=False)
        self.evidence()
        before = (self.directory / "work.json").read_bytes()
        check = self.step("finish", "--check")
        self.assertEqual(set(check["close_assignments"]), {parent, child, prepared})
        self.assertEqual((self.directory / "work.json").read_bytes(), before)
        command = ["--revision", str(check["revision"]), "finish", "--request-id", "complete"]
        invoke = [*self.entry, "--work", self.work_id, *command]
        outcomes = []
        for attempt in self.race(invoke, invoke):
            self.assertEqual(attempt.returncode, 0, attempt.stderr)
            outcomes.append(json.loads(attempt.stdout))
        self.assertEqual({outcome["status"] for outcome in outcomes}, {"complete"})
        self.assertEqual({outcome["revision"] for outcome in outcomes}, {check["revision"] + 1})
        self.assertEqual(sum(outcome.get("reused", False) for outcome in outcomes), 1)
        self.assertTrue(self.step(*command)["reused"])
        self.assertEqual(self.step("--as", child, "context")["reason"], "optional investigation ended")
        self.step("--as", child, "publish", "late", "file", "--format", "text", expected=2)
        self.handoff(child, expected=2)
        pending = self.step("resume")["pending_host_cleanup"]
        self.assertEqual(set(pending), {parent, child, prepared})
        self.assertIsNone(pending[prepared])
        self.step("session", "interrupt", "--assignment", prepared, expected=2)
        self.step("withdraw", "--assignment", prepared, "--reason", "checked host, session never started")
        stop = self.step("session", "interrupt", "--assignment", child)
        self.assertEqual(stop["call"]["arguments"]["target"], "session-" + child)
        self.step("withdraw", "--assignment", child, "--session-id", "session-" + child, "--reason", "host stopped")
        self.assertEqual(set(self.step("status")["pending_host_cleanup"]), {parent})
        self.start("optional")
        late = self.delegate("--output-dir", "late")
        move = ["transition", "--architecture", "solo", "--name", "signoff", "--reason", "handover"]
        preview = self.step(*move, "--check")
        self.assertEqual(set(preview["close_assignments"]), {late})
        self.step("--revision", str(preview["revision"]), *move, "--request-id", "switch")
        self.assertEqual(self.step("--as", late, "context")["status"], "withdrawn")
        self.evidence()
        self.assertEqual(self.step("finish")["status"], "complete")

    def test_work_item_storage_and_requirements(self):
        activation = self.start("shared-work", "--require", "delegation", "--stage-require", "workspace")
        self.assertEqual(activation["work_requirements"], ["delegation"])
        self.assertEqual(activation["stage_requirements"], ["workspace"])
        self.assertEqual({p.name for p in self.directory.iterdir()}, {"work.json", "work.lock", "architecture"})
        record = json.loads((self.directory / "work.json").read_text())
        self.assertEqual(record["schema_version"], 4)
        self.assertEqual(record["work_id"], self.work_id)
        self.assertEqual(self.step("resume")["work_id"], self.work_id)

    def test_standalone_host_adapter_and_external_architecture(self):
        package = self.install(host="lab")
        adapter = package / "hosts/lab"
        adapter.mkdir()
        (adapter / "adapter.py").write_text("""TRELLIS_API=4
RECOVERY_ACTIONS=('stop','inspect')

def identity(env):
    return {'verified':True,'session_id':env.get('TEST_ACTOR','main-id'),'source':'lab',
            'remaining_depth':int(env['TEST_DEPTH']) if 'TEST_DEPTH' in env else None}

def spawn(request):
    assert set(request) == {'role', 'project', 'assignment_id', 'work_id', 'entry'}
    return {'execution':'proposal','role':request['role'],'project':request['project']}

def control(session_id, action, **options):
    return {'execution':'proposal','session_id':session_id,'action':action}
""")
        model = self.root / "modes/press"
        model.mkdir(parents=True)
        self.configure(architectures="modes", default_architecture="press")
        roles = {"writer": "write.md", "merger": "merge.md"}
        for name in roles.values():
            (model / name).write_text(name)
        spec = {
            "schema_version": 1,
            "architecture_api": 4,
            "version": "1",
            "title": "Press",
            "roles": roles,
            "permissions": {
                "main": ["delegate", "bind", "receive", "control", "manage", "finish", "deliver"],
                "writer": ["publish", "delegate", "bind", "control"],
                "merger": ["publish"],
            },
            "driver": "driver.py",
        }
        (model / "architecture.json").write_text(json.dumps(spec))
        (model / "driver.py").write_text("""from trellis.core.architectures import Assignment, Driver, Kernel, Reply

class Implementation(Driver):
    def observe(self, event, details):
        if event == 'activated':
            assert isinstance(self.kernel, Kernel) and self.kernel.expected == ()
            try:
                self.kernel.assignments['driver-only'] = None
            except TypeError:
                pass
            else:
                raise AssertionError('mutable assignment index')

    def authorize(self, action, details):
        for field in ('requests', 'member_requests', 'native', 'host', 'store', 'data'):
            assert not hasattr(self.kernel, field)
        if 'assignment_id' in details:
            assert 'assignment' not in details
            assert not hasattr(self.kernel.assignments[details['assignment_id']], 'member_key_digest')
        if action=='delegate' and details.get('role')=='merger':
            if not any(a.role=='writer' and a.status=='returned' for a in self.kernel.assignments.values()):
                raise ValueError('need a writer first')
        if action in ('deliver','finish') and 'merged@1' in self.kernel.artifacts:
            if details.get('deliver') != ['merged@1']:
                raise ValueError('press: select only the merged version')

    def prepare(self, request):
        assert isinstance(request, Assignment) and isinstance(request.inputs, tuple)
        assert not hasattr(request, 'member_key_digest')
        assert self.kernel.current(request.inputs)
        return {}

    def validate(self, request, reply):
        assert isinstance(reply, Reply) and request == self.kernel.assignments[request.id]
        try:
            reply.summary = 'driver-only'
        except AttributeError:
            pass
        else:
            raise AssertionError('mutable reply')

    def acceptance(self, *, phase, accepted, deliver, delivery_ids):
        finished = {self.kernel.assignments[k].role for k in accepted}
        for key in delivery_ids:
            assert self.kernel.deliveries[key].refs == deliver
            assert self.kernel.current_evidence('merge') == self.kernel.evidence[-1].revision
        return {'gaps': sorted({'writer','merger'} - finished)}
""")
        self.assertEqual(self.call("hosts"), ["lab"])
        self.assertEqual(self.call("architectures"), ["press"])
        self.assertEqual(set(self.call("discover")["architectures"]), {"press"})
        activation = self.start("press", "--delivery-dir", "output")
        self.assertEqual(activation["roles"], ["writer", "merger"])
        self.assertEqual(activation["expected"], [])
        self.assertNotIn("codex", str(activation).lower())
        self.env["TEST_DEPTH"] = "0"
        capacity = self.call("--remaining-depth", "3", "--work", self.work_id, "context", "--brief")["delegation"]
        self.assertEqual(capacity["remaining_depth"], 0)
        self.assertFalse(capacity["allowed"])
        self.env.pop("TEST_DEPTH")
        self.sources()
        self.assertIn(
            "writer first", self.step("delegate", "merger", "--question", "q", "--responsibility", "x", expected=2)
        )
        writer = self.delegate("--output-dir", "draft", "--input", "a@1", role="writer")
        self.env["TEST_ACTOR"] = "session-" + writer
        self.assertIn("--as", self.step("status", expected=2))
        self.publish("draft", ("a@1",), actor=writer)
        self.env.pop("TEST_ACTOR")
        self.assertEqual(self.handoff(writer, "draft@1")["reply"]["summary"], "read back")
        self.assertIn("a@1", self.step("status", "--detail")["assignments"][writer]["inputs"])
        self.assertIn("merger", self.step("finish", "--check", expected=1)["gaps"])
        merger = self.delegate("--output-dir", "final", "--input", "draft@1", "--input", "b@1", role="merger")
        wrong_key = self.member_command(merger)
        wrong_key[wrong_key.index(self.members[merger][-1])] = self.members[writer][-1]
        self.assertIn("member key", self.call("context", expected=2, entry=wrong_key))
        hosts = adapter.parent
        parked = hosts.with_name("disabled-hosts")
        hosts.rename(parked)
        try:
            self.publish("merged", ("draft@1", "b@1"), actor=merger)
        finally:
            parked.rename(hosts)
        self.handoff(merger, "merged@1")
        self.evidence("merged@1")
        resumed = self.step("resume")
        self.assertEqual(set(resumed["accepted"]), {writer, merger})
        check = self.step("finish", "--check", "--deliver", "merged@1", expected=1)
        self.assertTrue(check["content_ready"])
        team = self.step("team")
        self.assertEqual(len(team["team"]), 2)
        self.assertEqual(team["revision"], resumed["revision"])
        self.step("deliver", "--ref", "merged@1", "--request-id", "d1")
        self.assertTrue(self.step("status", "--delivery", "d1")["ready"])
        self.step("finish", "--check", "--deliver", "draft@1", expected=2)
        self.step("finish", "--delivery", "d1")
        self.assertTrue((self.root / "output/merged.csv").exists())
        self.start("press")
        parent = self.delegate(role="writer", bind=True)
        hosts.rename(parked)
        try:
            child = self.delegate(role="writer", parent=parent)
            self.assertEqual(self.step("--as", child, "context")["actor"]["id"], child)
            self.configure(architectures="modes", default_architecture="press", hosts={"lab": {"available": ["delegation"]}})
            self.assertNotIn("session", self.step("--as", parent, "context")["actions"])
            self.assertIn("control", self.step("--as", parent, "session", "inspect", "--assignment", child, expected=2))
        finally:
            parked.rename(hosts)
        self.configure(architectures="modes", default_architecture="press")
        self.step("cancel", "stop")
        self.assertEqual(self.step("session", "stop", "--assignment", parent)["call"]["action"], "stop")
        self.step("session", "interrupt", "--assignment", parent, expected=2)
        operation = self.step("--as", parent, "session", "inspect", "--assignment", child)["operation"]
        self.assertEqual(operation["action"], "inspect")
        self.assertTrue(operation["recovery"])

    def test_discovery_and_work_item_views(self):
        discovery = self.call("discover")
        self.assertEqual(discovery, self.call("discover", "--brief"))
        self.assertNotIn("trellis_api", discovery)
        detail = self.call("discover", "--detail")
        self.assertEqual(detail["trellis_api"], 4)
        self.assertEqual(detail["architecture_api"], 4)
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
        data["schema_version"] = 3
        f.write_text(json.dumps(data))
        before = f.read_bytes()
        self.assertIn("expected schema_version 4", self.step("decide", "wrong", expected=2))
        self.assertEqual(before, f.read_bytes())
