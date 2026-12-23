"""Exercise extension boundaries without relying on built-in collaborators."""

import json
import shutil
import sys

from cli_fixture import PACKAGE, ProjectCase


class Plugins(ProjectCase):
    def test_standalone_replacement_for_both_plugin_sets(self):
        package = self.root / "trellis"
        shutil.copytree(
            PACKAGE,
            package,
            ignore=shutil.ignore_patterns("tests", "todo", "__pycache__", "codex", "architectures"),
        )
        adapter = package / "hosts/lab"
        adapter.mkdir()
        (adapter / "adapter.py").write_text("""TRELLIS_API=2
RECOVERY_ACTIONS=('stop','inspect')

def identity(env):
    return {'verified':True,'session_id':env.get('TEST_ACTOR','main-id'),'source':'lab',
            'remaining_depth':int(env['TEST_DEPTH']) if 'TEST_DEPTH' in env else None}

def spawn(request):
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
            "trellis_api": 2,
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
        (model / "driver.py").write_text("""from trellis.plugins import Driver, read_json, write_json

class Implementation(Driver):
    def observe(self, event, goal, details):
        if event == 'activated':
            goal['expected'].append('driver-only')

    def authorize(self, action, actor, goal, details):
        assert {'requests', 'member_requests', 'native', 'host'}.isdisjoint(goal)
        if 'assignment' in details:
            assert 'member_key_digest' not in details['assignment']
        if action=='delegate' and details.get('role')=='merger':
            if not any(a['role']=='writer' and a['status']=='returned' for a in goal['assignments'].values()):
                raise ValueError('need a writer first')
        if action in ('deliver','finish') and 'merged@1' in goal['artifacts']:
            if details.get('deliver') != ['merged@1']:
                raise ValueError('press: select only the merged version')

    def prepare(self, request):
        assert 'member_key_digest' not in request
        request['inputs'].clear()
        return {}

    def validate(self, request, reply):
        request['inputs'].clear()
        reply['summary'] = 'driver-only'

    def gaps(self,goal,accepted,deliver):
        finished={goal['assignments'][k]['role'] for k in accepted}
        return sorted({'writer','merger'} - finished)
""")
        self.entry = [
            sys.executable,
            "-IBS",
            str(package),
            "--project",
            str(self.root),
            "--host",
            "lab",
            "--available",
            "local-files,delegation,control",
        ]
        self.assertEqual(self.call("hosts"), ["lab"])
        self.assertEqual(self.call("architectures"), ["press"])
        self.assertEqual(set(self.call("discover")["architectures"]), {"press"})
        activation = self.start("press", "--delivery-dir", "output")
        self.assertEqual(activation["roles"], ["writer", "merger"])
        self.assertEqual(activation["expected"], [])
        self.assertNotIn("codex", str(activation).lower())
        self.env["TEST_DEPTH"] = "0"
        capacity = self.call("--remaining-depth", "3", "--goal", self.gid, "context", "--brief")["delegation"]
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
        self.assertEqual(len(self.step("resume")["accepted"]), 2)
        for _ in range(2):
            check = self.step("finish", "--check", "--deliver", "merged@1", expected=1)
            self.assertTrue(check["content_ready"])
            self.assertEqual(len(self.step("team")["team"]), 2)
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
            limited = [*self.members[parent], "--available", "local-files"]
            self.assertNotIn("session", self.call("context", entry=limited)["actions"])
            self.assertIn("control", self.call("session", "inspect", "--assignment", child, entry=limited, expected=2))
        finally:
            parked.rename(hosts)
        self.step("cancel", "stop")
        self.assertEqual(self.step("session", "stop", "--assignment", parent)["call"]["action"], "stop")
        self.step("session", "interrupt", "--assignment", parent, expected=2)
        operation = self.step("--as", parent, "session", "inspect", "--assignment", child)["operation"]
        self.assertEqual(operation["action"], "inspect")
        self.assertTrue(operation["recovery"])

    def test_no_application_access_including_discovery_and_team(self):
        trap = self.root / "apps/bad/application.json"
        trap.parent.mkdir(parents=True)
        trap.write_text("broken")
        self.configure()
        # Audit filesystem opens/listings and instrument stat calls before importing the entry point.
        bootstrap = """import os,runpy,sys
from pathlib import Path
root = os.path.abspath('apps')
def reject(value):
    if isinstance(value,(str,bytes,os.PathLike)):
        path = os.path.abspath(os.fsdecode(value))
        if path == root or path.startswith(root+os.sep):
            raise AssertionError('unexpected app access')
def hook(event,args):
    if event in ('open','os.scandir','os.listdir','os.chdir'):
        reject(args[0])
old = os.stat
def check(path,*args,**kwargs):
    reject(path)
    return old(path,*args,**kwargs)
os.stat = check
sys.addaudithook(hook)
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')"""
        self.entry[2:2] = ["-c", bootstrap]
        self.assertNotIn("applications", self.call("discover"))
        discovery = self.call("discover")
        self.assertEqual(discovery, self.call("discover", "--brief"))
        self.assertNotIn("trellis_api", discovery)
        self.assertEqual(self.call("discover", "--detail")["trellis_api"], 2)
        self.assertEqual(set(discovery["architectures"]), set(self.call("architectures")))
        self.assertTrue(all(spec["summary"] for spec in discovery["architectures"].values()))
        offered = self.call(
            "--available", "local-files,offline", "--available", "delegation", "discover", entry=self.entry[:-2]
        )
        self.assertEqual(offered["available"], ["delegation", "local-files", "offline"])
        self.start("delegated-work", "--delivery-dir", "deliver")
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
        self.step("resume")
        self.step("artifacts")
        self.step("deliver", "--request-id", "one", "--ref", "table@1")
        self.step("finish", "--delivery", "one")
        text = (self.directory / "goal.json").read_text()
        for field in ("operations", "versions", "capabilities", "task_id", "interfaces", "operation"):
            self.assertNotIn('"' + field + '":', text)
        for name in (
            "application.py",
            "architecture.py",
            "catalog.py",
            "operations.py",
            "registry.py",
            "starter",
            "app_contract.py",
            "gateway.py",
            "goals/invocation.py",
        ):
            self.assertFalse((PACKAGE / name).exists())

    def test_architecture_snapshot_and_host_capability_ceiling(self):
        self.configure(hosts={"codex": {"available": ["offline", "local-files"]}})
        self.call("activate", "--outcome", "x", "--architecture", "delegated-work", expected=2)
        self.start()
        self.configure(default_architecture="solo")
        self.assertEqual(self.step("status")["architecture"], "shared-work")
        self.step("delegate", "member", "--question", "q", "--responsibility", "r", expected=2)
        self.assertNotIn("delegate", self.step("context")["actions"])
        self.entry = self.entry[:-2]
        self.call("activate", "--outcome", "x", "--architecture", "delegated-work", expected=2)
        self.call(
            "activate", "--outcome", "x", "--architecture", "solo", "--require", "independent-review", expected=2
        )

    def test_entry_and_exposure(self):
        skill = PACKAGE / "hosts/codex/SKILL.md"
        public_guide = PACKAGE / "docs/README.md"
        guides = [PACKAGE / "docs" / name for name in ("sessions.md", "results.md")]
        if (PACKAGE.parent / "bin/trellis").is_file():
            installed_skill = PACKAGE.parent / ".agents/skills/trellis/SKILL.md"
            self.assertTrue(skill.samefile(installed_skill))
            self.assertTrue((installed_skill.parent / "../../docs/README.md").samefile(public_guide))
        self.assertTrue((skill.parent / "scripts/trellis").is_file())
        instructions = skill.read_text()
        self.assertIn("scripts/trellis", instructions)
        self.assertIn("trellis/docs/README.md", instructions)
        for command in ("activate --", "context --wait-bound", "handoff --", "--goal ID resume", "finish --check"):
            self.assertNotIn(command, instructions)
        bootstrap = """import runpy,sys
class NoAdapterImport:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith('trellis.hosts.codex'):
            raise AssertionError('the generic entry imported the adapter')
sys.meta_path.insert(0, NoAdapterImport())
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')"""
        generic = [sys.executable, "-IBS", "-c", bootstrap, str(PACKAGE), "--project", str(self.root), "--host", "codex"]
        redirected = self.call("discover", entry=generic, expected=2)
        self.assertIn(f"use the codex adapter script: {skill.parent / 'scripts/trellis'}", redirected)
        for guide in [skill, *guides]:
            contents = guide.read_text()
            for obsolete in (
                "bin/trellis",
                "--host codex",
                "request_schema",
                "--persist",
                "--goal -",
                "--app ",
                "invoke ",
                "--capability",
                "--user-architecture",
                "可以顺序完成的工作选",
                "单会话实施的架构",
                "--by model",
            ):
                self.assertNotIn(obsolete, contents)
        for surface in [skill, skill.parent / "adapter.py"]:
            contents = surface.read_text()
            for builtin in ("solo", "shared-work", "delegated-work"):
                self.assertNotIn(builtin, contents, surface.name)
        for name in (
            "init-app",
            "modules",
            "check",
            "describe",
            "list",
            "command",
            "assignment",
            "tasks",
            "audit",
            "read",
            "export",
            "invoke",
            "run",
            "abandon",
            "review",
            "grant-input",
        ):
            self.call(name, expected=2)
        self.call("discover", "junk", expected=2)
        self.call("--app", "sample", "discover", expected=2)
        self.call("activate", "--application", "sample", "--outcome", "x", expected=2)
        self.call("activate", "--user-architecture", "solo", "--outcome", "x", expected=2)
        self.call("activate", "--outcome", "x", "--persist", expected=2)
        self.call("--goal", "-", "context", expected=2)

    def test_incompatible_goals_are_never_written(self):
        self.start("solo")
        f = self.directory / "goal.json"
        data = json.loads(f.read_text())
        data["schema_version"] = 1
        f.write_text(json.dumps(data))
        before = f.read_bytes()
        self.assertIn("expected schema_version 2", self.step("decide", "wrong", expected=2))
        self.assertEqual(before, f.read_bytes())
