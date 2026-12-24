"""Host events use normal identities, work item commits and binding checks."""

from functools import partial

from cli_fixture import ProjectCase
from trellis.cli.models import Architecture
from trellis.cli.project import Project
from trellis.core import Actor, InvalidState, PermissionDenied, Request, Runtime
from trellis.hosts import Host


class HostObservations(ProjectCase):
    def setUp(self):
        super().setUp()
        self.env["CODEX_THREAD_ID"] = "principal"
        self.start("delegated-work")
        project = Project(self.root)
        self.host = Host("codex", project)
        self.loader = partial(Architecture, project=project)
        self.runtime = Runtime(project, self.loader)
        self.key = self.delegate(bind=False)
        self.call_info = {"assignment": self.key, "parent_thread": "principal", "call_id": "call-1"}

    def observe(self, **extra):
        return self.host.observe_assignment(self.work_id, self.loader, Request("host:launch", {**self.call_info, **extra}))

    def test_persisted_creation_is_not_binding(self):
        main = self.runtime.open(self.work_id, actor=Actor(self.host.environment))
        with self.assertRaises(PermissionDenied):
            main.execute(Request("host:launch", self.call_info))
        with self.assertRaises(PermissionDenied):
            self.observe(parent_thread="other")
        with self.assertRaises(InvalidState):
            self.observe(session_id="child")
        self.observe()
        self.assertTrue(self.observe()["reused"])
        node, = self.step("team")["team"]
        self.assertEqual(node["progress"], "awaiting-creation-receipt")
        self.observe(session_id="child", thread_id="thread")
        self.assertEqual(self.step("team")["team"][0]["progress"], "created")
        self.assertEqual(self.step("--as", self.key, "context", expected=1)["pending"], "bind")
        self.step("bind", "--assignment", self.key, "--session-id", "other", expected=2)
        request = Request("bind", {"assignment": self.key, "session_id": "child", "thread_id": "thread"})
        result = self.host.observe_assignment(self.work_id, self.loader, request)
        self.assertEqual(result["assignment"]["source"], "host")
        self.assertEqual(self.step("--as", self.key, "context")["actor"]["id"], self.key)

    def test_no_call_reassignment_or_contradictory_results(self):
        self.observe()
        other = self.delegate(bind=False)
        with self.assertRaises(InvalidState):
            self.observe(assignment=other)
        self.observe(session_id="child")
        with self.assertRaises(InvalidState):
            self.observe(session_id="other")
        with self.assertRaises(InvalidState):
            self.observe(call_id="another")
        launch = self.step("resume")["assignments"][self.key]["launch"]
        self.assertEqual(launch["session_id"], "child")
