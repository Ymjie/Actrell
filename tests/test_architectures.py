"""Exercise architecture loading, kernel contracts and host integration."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from cli_fixture import CORE, PACKAGE, ProjectCase


class Architectures(ProjectCase):
    def test_concurrent_driver_initialization_and_failed_reload(self):
        from concurrent.futures import ThreadPoolExecutor
        from trellis.catalog.drivers import load_driver

        path = self.root / "driver.py"
        path.write_text("""import sys, time
from trellis.capabilities.architectures import Driver

class Implementation(Driver):
    pass

time.sleep(0.01)
assert sys.modules[__name__].Implementation is Implementation
""")
        with ThreadPoolExecutor(max_workers=4) as pool:
            drivers = list(pool.map(lambda _: load_driver(path, self.root), range(4)))
        name = drivers[0].__module__
        previous = sys.modules[name]
        self.assertIn(previous.Implementation, drivers)
        path.write_text("print('module output')")
        with self.assertRaisesRegex(ValueError, "instead of printing"):
            load_driver(path, self.root)
        self.assertIs(sys.modules[name], previous)

    def test_architectures_run_from_a_separate_catalog(self):
        self.install()
        outside = self.enterContext(tempfile.TemporaryDirectory(prefix="external catalog "))
        catalog = Path(outside) / "models"
        shutil.copytree(PACKAGE / "tests/catalog", catalog)
        self.configure(architectures=str(catalog))
        installed = {path.parent.name for path in catalog.glob("*/architecture.json")}
        self.assertEqual(set(self.call("architectures")), installed)
        guide = catalog / "flow/main.md"
        self.assertEqual(self.start("flow")["instructions"], guide.read_text())
        self.step("coord", "note", "--text", "catalog loaded")
        move = ["transition", "--architecture", "author", "--name", "implement", "--reason", "assign"]
        preview = self.step(*move, "--check")
        self.step("--revision", str(preview["revision"]), *move, "--request-id", "next")
        history = self.step("coord", "--stage", "s1", "inspect")["coord"]
        self.assertEqual(history["notes"][0], "catalog loaded")
        self.evidence()
        self.handoff(self.delegate())
        self.assertEqual(self.step("finish")["status"], "complete")

    def test_driver_and_helpers_must_use_the_public_interface(self):
        self.install()
        model = self.root / "models/custom"
        model.mkdir(parents=True)
        self.configure(architectures="models", default_architecture="custom")
        manifest = model / "architecture.json"
        spec = {"schema_version": 1, "title": "Custom", "driver": "driver.py"}
        manifest.write_text(json.dumps({**spec, "architecture_api": 3}))
        self.assertIn("architecture_api 6", self.call("activate", "--outcome", "x", expected=2))
        manifest.write_text(json.dumps({**spec, "architecture_api": 6}))
        driver = model / "driver.py"
        driver.write_text("from trellis.capabilities.state import WorkItem")
        self.assertIn("custom", self.call("discover")["architectures"])
        self.assertIn("only trellis.capabilities.architectures", self.call("activate", "--outcome", "x", expected=2))
        driver.write_text("from ..helper import Implementation")
        (model.parent / "helper.py").write_text("import trellis.cli")
        self.assertIn("only trellis.capabilities.architectures", self.call("activate", "--outcome", "x", expected=2))
        self.assertFalse((self.root / ".trellis/work").exists())

    def test_architecture_closes_optional_tree_and_retains_cleanup(self):
        model = self.root / "models/optional"
        shutil.copytree(PACKAGE / "tests/catalog/basic", model.parent / "basic")
        model.mkdir(parents=True)
        self.configure(architectures="models", default_architecture="optional")
        (model / "member.md").write_text("Investigate when useful")
        (model / "architecture.json").write_text(json.dumps({
            "schema_version": 1, "architecture_api": 6, "title": "Optional", "default_criterion": "outcome", "driver": "driver.py",
            "uses": ["provenance", "evidence"],
            "roles": {"member": "member.md"},
            "permissions": {
                "main": ["delegate", "bind", "handoff", "session", "withdraw", "close-assignment", "resume", "evidence", "finish", "transition"],
                "member": ["delegate", "bind", "publish"],
            },
        }))
        (model / "driver.py").write_text("""from trellis.capabilities.architectures import Decision, Driver, Operation

class Implementation(Driver):
    def decide(self, view, request):
        if request.action in ('finish', 'transition'):
            return Decision(operations=tuple(
                Operation("delegation", "close-assignment", {"assignment_id": key, "reason": 'optional investigation ended'})
                for key, item in reversed(list(view.ext("delegation").assignments.items()))
                if item.status in ('prepared', 'bound') and item.responsibility == 'read back'))
        return Decision()
""")
        self.start("optional")
        parent = self.delegate("--output-dir", "parent")
        child = self.delegate("--output-dir", "child", parent=parent)
        prepared = self.delegate("--output-dir", "unbound", bind=False)
        before = (self.directory / "work.json").read_bytes()
        blocked = self.step("finish", "--check", expected=1)
        self.assertFalse(blocked["ready"])
        self.assertEqual([change["id"] for change in blocked["changes"]], [prepared, child, parent])
        self.assertTrue(all(change["event"] == "closed" for change in blocked["changes"]))
        self.assertEqual((self.directory / "work.json").read_bytes(), before)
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
        move = ["transition", "--architecture", "basic", "--name", "signoff", "--reason", "handover"]
        preview = self.step(*move, "--check")
        self.assertEqual(set(preview["close_assignments"]), {late})
        self.step("--revision", str(preview["revision"]), *move, "--request-id", "switch")
        self.assertEqual(self.step("--as", late, "context")["status"], "withdrawn")
        self.evidence()
        self.assertEqual(self.step("finish")["status"], "complete")

    def test_work_item_storage_and_requirements(self):
        activation = self.start("flow", "--require", "delegation", "--stage-require", "workspace")
        self.assertEqual(activation["work_requirements"], ["delegation"])
        self.assertEqual(activation["stage_requirements"], ["workspace"])
        self.assertEqual({p.name for p in self.directory.iterdir()}, {"work.json", "work.lock", "architecture", "entry.json"})
        record = json.loads((self.directory / "work.json").read_text())
        self.assertEqual(record["schema_version"], 6)
        self.assertEqual(set(record), {"schema_version", "id", "revision", "status", "project", "host",
                                       "current_stage", "stages", "requests", "member_requests", "extensions"})
        self.assertEqual(set(record["extensions"]), {"provenance", "delegation", "delivery", "native_sync", "evidence"})
        self.assertEqual(record["id"], self.work_id)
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
            "architecture_api": 6,
            "version": "1",
            "title": "Press", "default_criterion": "outcome",
            "uses": ["provenance", "evidence", "delivery"],
            "roles": roles,
            "permissions": {
                "main": ["delegate", "bind", "handoff", "session", "withdraw", "close-assignment", "resume", "evidence", "add-input", "cancel", "finish", "deliver"],
                "writer": ["publish", "delegate", "bind", "session"],
                "merger": ["publish"],
            },
            "driver": "driver.py",
        }
        (model / "architecture.json").write_text(json.dumps(spec))
        (model / "driver.py").write_text("""from trellis.capabilities.architectures import Decision, Driver, Kernel

class Implementation(Driver):
    def observe(self, view, changes):
        if changes[0].event == 'activated':
            assert isinstance(view, Kernel) and view.ext("provenance").expected == ()
            try:
                view.ext("delegation").assignments['driver-only'] = None
            except TypeError:
                pass
            else:
                raise AssertionError('mutable assignment index')
        return view.state

    def decide(self, view, request):
        for field in ('requests', 'member_requests', 'native', 'host', 'store', 'data'):
            assert not hasattr(view, field)
        details = request.params
        if 'assignment' in details:
            assert not hasattr(view.ext("delegation").assignments[details['assignment']], 'member_key_digest')
        if request.action=='delegate' and details.get('role')=='merger':
            if not any(a.role=='writer' and a.status=='returned' for a in view.ext("delegation").assignments.values()):
                raise ValueError('need a writer first')
        if request.action in ('deliver','finish') and 'merged@1' in view.ext("provenance").artifacts:
            if details.get('deliver') != ('merged@1',):
                raise ValueError('press: select only the merged version')
        return Decision()

    def acceptance(self, view, selection):
        finished = {item.role for key,item in view.ext("delegation").assignments.items() if view.query("evidence", "accepted_receipt", key)}
        for key in selection.delivery_ids:
            assert view.ext("delivery").deliveries[key].refs == selection.deliver
            assert view.query("evidence", "valid_evidence", view.ext("evidence").evidence[-1].evidence_id)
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
        self.assertIn("belongs to assignment", self.step("status", expected=2))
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
        self.assertEqual(detail["architecture_api"], 6)
        self.assertEqual(set(discovery["architectures"]), set(self.call("architectures")))
        self.assertTrue(all(spec["summary"] for spec in discovery["architectures"].values()))
        self.assertIn("delegation", discovery["allowed"])
        self.start("author")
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
        self.call("activate", "--outcome", "x", "--architecture", "author", expected=2)
        self.start()
        self.configure(default_architecture="basic")
        self.assertEqual(self.step("status")["architecture"], "flow")
        self.assertIn("delegate", self.step("context")["actions"])
        changed = self.step("transition", "--name", "signoff", "--architecture", "author", "--reason", "sign", "--check")
        self.assertTrue(changed["ready"])
        self.call(
            "activate", "--outcome", "x", "--architecture", "basic", "--require", "independent-review", expected=2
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
        self.start("basic")
        f = self.directory / "work.json"
        data = json.loads(f.read_text())
        data["schema_version"] = 5
        f.write_text(json.dumps(data))
        before = f.read_bytes()
        self.assertIn("expected schema_version 6", self.step("decide", "wrong", expected=2))
        self.assertEqual(before, f.read_bytes())
