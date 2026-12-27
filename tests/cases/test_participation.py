"""Public calls from independent holders against one instance."""

from concurrent.futures import ThreadPoolExecutor
import json
import secrets
from time import time
from unittest import skipUnless
from unittest.mock import patch

from actrell import InvalidRequest, RequestConflict, Runtime
from actrell.kernel.values import canonical
from actrell.runtime.identity import Signer
from actrell.tools import call_tool
from . import IsolatedHome, write_method

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


DYNAMIC = """
from actrell.extensions.sqlite import Database, page

db = Database('counts.sqlite')

def initialize(ctx):
    with db.initialize(ctx) as connection:
        connection.execute('CREATE TABLE counted(name TEXT PRIMARY KEY, revision INTEGER)')
    ctx.state['open'] = ['甲', '乙']

def tasks(ctx):
    return {'柜': ctx.state['open']}

def observe(ctx):
    if ctx.ref == 'counted':
        with db.read(ctx) as connection:
            return page(connection, ctx, 'SELECT name FROM counted WHERE revision>? ORDER BY revision',
                        (ctx.since or 0,))
    return {'actions': {'登记': {}} if ctx.state['open'] else {}, 'can_finish': not ctx.state['open']}

def act(ctx):
    return db.apply(ctx, update)

def update(connection, ctx, revision):
    connection.execute('INSERT INTO counted VALUES (?, ?)', (ctx.task['key'], revision))
    assert ctx.task['actor_id'] == ctx.actor['actor_id']
    ctx.state['open'].remove(ctx.task['key'])
    return {'柜': ctx.task['key'], '人': ctx.actor['actor_id']}
"""

LOCAL = {"goal": "核实", "participation": [{"actions": ["record", "finish"], "level": "local"}]}


class Participants(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.runtime = Runtime(self.home / "project")

    def test_local_identity_and_replay(self):
        root = self.runtime.root
        write_method(self.runtime.root, "核实", LOCAL)
        view = self.runtime.start("project/核实", {})
        key = view["instance_id"]
        self.assertIn("record", view["actions"])
        self.assertNotIn("credential", view)
        other = Runtime(root, profile="other")
        other.read(key, "events")
        other.start("核实", {}, check=True)
        self.assertFalse(other.identity.exists())
        with ThreadPoolExecutor(4) as pool:
            people = list(pool.map(lambda _: other.read(key, "actor")["detail"], range(4)))
        self.assertTrue(all(actor == people[0] for actor in people))
        first = self.runtime.read(key, "actor")["detail"]
        self.assertNotEqual(people[0], first)
        self.assertEqual(self.runtime.read(key)["revision"], 1)
        args = {"action": "record", "values": {"name": "初稿", "value": 17}, "view_id": view["view_id"]}
        self.assertEqual(call_tool("actrell_act", args, project=root, profile="other")["code"], "identity.view")
        with self.assertRaises(InvalidRequest):
            other.read(view_id=view["view_id"], ref="handoff")
        for field in ("credential", "instance_id", "task_id", "request_id"):
            invalid = call_tool("actrell_act", {**args, field: "extra"}, project=root)
            self.assertEqual(invalid["code"], "field.unknown")
        self.assertTrue(self.runtime.act(**args, check=True)["check"])
        ok = self.runtime.act(**args)
        self.assertTrue(ok["accepted"])
        for _ in range(65):
            self.runtime.read(key)
        with self.assertRaises(InvalidRequest) as expired:
            self.runtime.read(view_id=view["view_id"], ref="events")
        self.assertIn("view_id", expired.exception.violation["parameters"]["latest"])
        self.assertTrue(Runtime(root).act(**args)["reused"])
        self.assertEqual(call_tool("actrell_act", args, project=root, profile="other")["code"], "identity.replay")
        for action in ("retry", "finish"):
            with self.assertRaises(RequestConflict) as conflict:
                self.runtime.act(view["view_id"], action)
            self.assertEqual(conflict.exception.violation["parameters"]["instance_id"], key)
        event = self.runtime.read(key, "events")["detail"]["items"]["2"]
        self.assertEqual(event["actor"], first)
        self.assertNotIn("statement", event)
        self.assertNotIn("proof", event)
        event = self.runtime.read(key, event["proof_ref"])["detail"]
        signer = Signer(self.runtime.identity, {})
        signer.verify(event["statement"], bytes.fromhex(event["proof"]))
        with self.assertRaises(InvalidRequest):
            signer.verify(dict(event["statement"], view_id="other"), bytes.fromhex(event["proof"]))

    def test_concurrent_claim_transfer_release_and_new_round(self):
        data = {"goal": "验收", "records": False, "flow": {"initial": "待验", "states": {
            "待验": {"actions": {"补记": {"to": "待验"}, "通过": {"to": "已验"}}},
            "已验": {"can_finish": True, "actions": {"再验": {"to": "待验"}}}}},
            "participation": [{"actions": ["补记", "通过"], "task": "验收", "level": "local"}]}
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.home / backend, config={"storage": {"backend": backend}})
            write_method(runtime.root, "检查", data)
            key = runtime.start("project/检查", {})["instance_id"]
            people = [Runtime(runtime.root, profile=name) for name in ("甲", "乙")]
            views = [person.read(key)["view_id"] for person in people]
            task_id, = runtime.read(key, "tasks")["detail"]["items"]

            def take(index):
                try:
                    return people[index].act(views[index], "领取验收")
                except InvalidRequest as error:
                    self.assertEqual(error.code, "claim.stale")
                    self.assertIn("waiting", error.violation["parameters"]["latest"])
                    return None

            self.assertTrue(people[0].act(views[0], "领取验收", check=True)["check"])
            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(take, range(2)))
            self.assertEqual(results.count(None), 1)
            index = 1 - results.index(None)
            owner, other = people[index], people[1 - index]
            claim = results[index]
            self.assertIn("通过", claim["actions"])
            note = owner.act(claim["view_id"], "补记")
            self.assertTrue(owner.act(claim["view_id"], "补记")["reused"])
            target = other.read(key, "actor")["detail"]["actor_id"]
            handoff = owner.read(view_id=note["view_id"], ref="handoff")
            handed = owner.act(handoff["view_id"], "转交验收", {"接手者": target})
            self.assertNotIn("领取验收", handed["actions"])
            with self.assertRaises(InvalidRequest):
                owner.act(note["view_id"], "通过")
            with self.assertRaises(InvalidRequest):
                other.act(views[1 - index], "领取验收")
            claimed = other.act(other.read(key)["view_id"], "领取验收")
            handoff = other.read(view_id=claimed["view_id"], ref=claimed["handoff_ref"])
            free = other.act(handoff["view_id"], "释放验收")
            again = other.act(free["view_id"], "领取验收")
            with self.assertRaises(InvalidRequest) as stale:
                other.act(claimed["view_id"], "通过")
            self.assertEqual(stale.exception.code, "claim.stale")
            passed = other.act(again["view_id"], "通过")
            self.assertFalse(runtime.read(key, "tasks")["detail"]["items"])
            other.act(passed["view_id"], "再验")
            self.assertNotIn(task_id, runtime.read(key, "tasks")["detail"]["items"])
            events = runtime.read(key, "events")["detail"]["items"]
            self.assertEqual(events["3"]["claim_id"], events["2"]["claim_id"])
            self.assertNotEqual(events["5"]["claim_id"], events["2"]["claim_id"])
            self.assertEqual(events["3"]["actor"], owner.read(key, "actor")["detail"])
            facts, = runtime.read(name="检查", ref="usage")["versions"]
            self.assertEqual(facts["participants"], 2)
            self.assertEqual(facts["controls"], {"@claim": 3, "@transfer": 1, "@release": 1})
            proof = runtime.read(key, "replay", against={"name": "检查"})
            self.assertEqual(proof["status"], "compatible", proof)

    def test_dynamic_parallel_and_signed_interruption(self):
        folder = self.library / "dynamic"
        folder.mkdir(parents=True)
        (folder / "ARCHITECTURE.md").write_text("核实")
        (folder / "architecture.py").write_text(DYNAMIC)
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.home / backend, config={"storage": {"backend": backend}})
            version = runtime.architectures("dynamic")["version"]
            runtime.trust("dynamic", version=version)
            definition = {"goal": "核实", "records": False, "participation": [
                {"actions": ["登记"], "task": "柜", "level": "local"}]}
            candidate = runtime.compile("dynamic", version=version, definition=definition)
            view = runtime.start("dynamic", {}, definition_id=candidate["definition_id"], trial=True)
            key = view["instance_id"]
            first = runtime.read(key, "actor")["detail"]
            page = runtime.read(key, "menu", limit=1)
            self.assertEqual(list(page["actions"]), ["领取甲"])
            second = runtime.read(key, "menu", offset=page["next_offset"], limit=1)
            with self.assertRaises(InvalidRequest):
                runtime.act(page["view_id"], "领取乙")
            runtime.act(page["view_id"], "领取甲")
            both = runtime.act(second["view_id"], "领取乙")
            self.assertEqual(set(both["actions"]), {"登记·甲", "登记·乙"})
            independent = runtime.read(key, "action/登记·乙")
            with self.assertRaises(InvalidRequest):
                runtime.act(both["view_id"], "登记")
            tx = "file.FileTransaction" if backend == "file" else "sqlite.SQLiteTransaction"
            with patch("actrell.storage." + tx + ".commit", side_effect=OSError), self.assertRaises(OSError):
                runtime.act(both["view_id"], "登记·甲")
            recovery = runtime.read(key)["view_id"]
            with self.assertRaises(InvalidRequest):
                Runtime(runtime.root, profile="other").act(recovery, "retry")
            instance = runtime.open(key)
            journal = instance._journal(instance._snapshot())
            original = journal.read_bytes()
            pending = json.loads(original)
            pending["task"]["key"] = "乙"
            journal.write_text(json.dumps(pending))
            with self.assertRaises(InvalidRequest) as denied:
                runtime.act(recovery, "retry")
            self.assertEqual(denied.exception.code, "identity.signature")
            journal.write_bytes(original)
            resumed = runtime.act(recovery, "retry")
            self.assertEqual(resumed["result"], {"柜": "甲", "人": first["actor_id"]})
            self.assertTrue(runtime.act(recovery, "retry")["reused"])
            self.assertTrue(runtime.act(both["view_id"], "登记·甲")["reused"])
            self.assertIn("登记", resumed["actions"])
            self.assertEqual(resumed["targets"], {"登记": "乙"})
            result = runtime.act(independent["view_id"], "登记·乙")
            self.assertEqual(result["result"]["柜"], "乙")
            self.assertIn("finish", result["actions"])
            first_page = runtime.read(key, "counted", limit=1)["detail"]
            self.assertEqual(first_page, {"items": [{"name": "甲"}], "next_offset": 1})
            tail = runtime.read(key, "counted", since=resumed["revision"])["detail"]
            self.assertEqual(tail, {"items": [{"name": "乙"}]})
            sealed = runtime.act(result["view_id"], "finish", {"result": 2})
            self.assertTrue(sealed["completed"])

    def issue(self, subject, *, expires=None):
        key = Ed25519PrivateKey.generate()
        cert = {"issuer": "lab", "subject": subject, "public_key": key.public_key().public_bytes_raw().hex(),
                "expires": int(time()) + 300 if expires is None else expires}
        person = Runtime(self.runtime.root, profile=secrets.token_hex(8))
        person.identity.parent.mkdir(parents=True)
        person.identity.write_text(json.dumps({
            "secret": key.private_bytes_raw().hex(), "certificate": cert,
            "attestation": self.authority.sign(canonical(cert).encode()).hex()}))
        return person

    @skipUnless(Ed25519PrivateKey, "requires cryptography")
    def test_verified_subject_and_pinned_issuer(self):
        definition = {"goal": "审稿", "participation": [{"actions": ["record"], "level": "verified"},
                      {"actions": ["finish"], "task": "复核", "level": "verified",
                       "different_from": "record", "release_by": "record"}]}
        runtime = self.runtime
        write_method(runtime.root, "复核", definition)
        with self.assertRaises(InvalidRequest):
            runtime.start("project/复核", {})
        self.authority = Ed25519PrivateKey.generate()
        (self.home / "issuers.json").write_text(json.dumps({"lab": self.authority.public_key().public_bytes_raw().hex()}))
        first, other, reviewer = self.issue("李"), self.issue("李"), self.issue("陈")
        view = first.start("project/复核", {})
        key = view["instance_id"]
        self.assertNotIn("finish", view["actions"])
        first.act(view["view_id"], "record", {"name": "稿", "value": "初版"})
        same = other.read(key)
        self.assertEqual(other.read(key, "actor"), first.read(key, "actor"))
        self.assertEqual(same["blocked"]["finish"], "identity.same_subject")
        evidence = runtime.read(key, "proof/2")["detail"]
        self.assertNotIn("secret", evidence)
        roots = json.loads((self.home / "issuers.json").read_text())
        Signer(other.identity, roots).verify_pending(evidence, roots, evidence["statement"])
        with self.assertRaises(InvalidRequest) as caught:
            other.act(same["view_id"], "finish", {"result": 0})
        self.assertEqual(caught.exception.code, "identity.same_subject")
        with self.assertRaises(InvalidRequest):
            self.issue("陈", expires=1).read(key)
        self.authority = Ed25519PrivateKey.generate()
        (self.home / "issuers.json").write_text(json.dumps({"lab": self.authority.public_key().public_bytes_raw().hex()}))
        with self.assertRaises(InvalidRequest):
            self.issue("陈").read(key)
        claim = reviewer.act(reviewer.read(key)["view_id"], "领取复核")
        owner = first.read(key, "handoff")
        first.act(owner["view_id"], "释放复核")
        with self.assertRaises(InvalidRequest):
            reviewer.act(claim["view_id"], "finish", {"result": 1})
        view = reviewer.act(reviewer.read(key)["view_id"], "领取复核")
        self.assertTrue(reviewer.act(view["view_id"], "finish", {"result": 1})["completed"])
        proof = runtime.read(key, "replay", against={"name": "复核"})
        self.assertEqual(proof["status"], "compatible", proof)
