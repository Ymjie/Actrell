"""Public calls from independent holders against one instance."""

from concurrent.futures import ThreadPoolExecutor
import json
import secrets
from time import time
from unittest import skipUnless
from unittest.mock import patch

from actrell import InvalidRequest, Runtime
from actrell.kernel.values import canonical
from actrell.runtime.identity import Signer
from actrell.tools import call_tool
from . import IsolatedHome, write_method

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


DYNAMIC = """
from actrell.sqlite import Database, page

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
        self.directory = self.home / "credentials"
        self.runtime = Runtime(self.home / "project")

    def test_local_identity_and_replay(self):
        root = self.runtime.root
        write_method(self.runtime.root, "核实", LOCAL)
        view = self.runtime.start("project/核实", {})
        key = view["instance_id"]
        self.assertEqual(list(view["actions"]), ["@join"])
        self.runtime.act(key, "@join", check=True)
        self.assertFalse(self.directory.exists())
        first = self.runtime.act(key, "@join", request_id="a")
        second = self.runtime.act(key, "@join", request_id="b")
        self.assertNotEqual(first["view_id"], second["view_id"])
        self.assertEqual(self.runtime.act(key, "@join", request_id="a"), first)
        self.assertEqual(self.runtime.read(key)["revision"], 1)
        args = {"instance_id": key, "action": "record", "values": {"name": "初稿", "value": 17},
                "view_id": first["view_id"], "request_id": "submit"}

        def submit(handle):
            return call_tool("actrell_act", dict(args, credential=handle), project=root)

        self.assertEqual(submit(second["credential"])["code"], "identity.view")
        self.assertEqual(submit(first["actor"]["actor_id"])["code"], "identity.credential")
        ok = submit(first["credential"])
        self.assertTrue(ok["accepted"])
        self.assertTrue(submit(first["credential"])["reused"])
        self.assertEqual(submit(second["credential"])["code"], "identity.replay")
        self.assertEqual(self.runtime.read(key, credential=first["credential"])["view_id"], ok["view_id"])
        event = self.runtime.read(key, "events")["detail"]["items"]["2"]
        self.assertNotIn(first["credential"], json.dumps(event))
        self.assertEqual(event["actor"], first["actor"])
        self.assertNotIn("statement", event)
        self.assertNotIn("proof", event)
        event = self.runtime.read(key, event["proof_ref"])["detail"]
        signer = Signer(self.home, first["credential"], {})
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
            people = [runtime.act(key, "@join") for _ in range(2)]
            task_id = people[0]["tasks"][0]["task_id"]

            def submit(person, view, action, values=None, **extra):
                params = dict(instance_id=key, action=action, values=values or {}, credential=person["credential"],
                              view_id=view["view_id"], **extra)
                return call_tool("actrell_act", params, project=runtime.root)

            def take(person):
                return submit(person, person, "@claim")

            self.assertTrue(submit(people[0], people[0], "@claim", check=True)["check"])
            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(take, people))
            self.assertEqual(sum(result["accepted"] for result in results), 1, results)
            index = next(i for i, result in enumerate(results) if result["accepted"])
            owner, other = people[index], people[1 - index]
            claim = results[index]
            self.assertIn("通过", claim["actions"])
            self.assertEqual(claim["result"]["task_id"], task_id)
            note = submit(owner, claim, "补记", request_id="first")
            self.assertTrue(submit(owner, claim, "补记", request_id="first")["reused"])
            handed = submit(owner, note, "@transfer", {"to": other["actor"]["actor_id"]})
            self.assertNotIn("@claim", handed["actions"])
            self.assertFalse(submit(owner, note, "通过")["accepted"])
            self.assertFalse(submit(other, other, "@claim")["accepted"])
            current = Runtime(runtime.root).read(key, credential=other["credential"])
            claimed = submit(other, current, "@claim")
            self.assertNotEqual(claimed["result"]["claim_id"], claim["result"]["claim_id"])
            free = submit(other, claimed, "@release")
            again = submit(other, free, "@claim")
            self.assertEqual(submit(other, claimed, "通过")["code"], "claim.stale")
            passed = submit(other, again, "通过")
            self.assertEqual(passed["tasks"], [])
            restarted = submit(other, passed, "再验")
            self.assertNotEqual(restarted["tasks"][0]["task_id"], task_id)
            event = runtime.read(key, "events")["detail"]["items"]["3"]
            self.assertEqual(event["claim_id"], claim["result"]["claim_id"])
            self.assertEqual(event["actor"], owner["actor"])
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
            first, other = runtime.act(key, "@join"), runtime.act(key, "@join")
            left, right = [row["task_id"] for row in view["tasks"]]
            old = runtime.act(key, "@claim", {"task_id": left}, credential=first["credential"], view_id=first["view_id"])
            both = runtime.act(key, "@claim", {"task_id": right}, credential=first["credential"], view_id=old["view_id"])
            with self.assertRaises(InvalidRequest):
                runtime.act(key, "登记", credential=first["credential"], view_id=both["view_id"])
            tx = "file.FileTransaction" if backend == "file" else "sqlite.SQLiteTransaction"
            with patch("actrell.storage." + tx + ".commit", side_effect=OSError), self.assertRaises(OSError):
                runtime.act(key, "登记", task_id=left, credential=first["credential"], view_id=both["view_id"])
            with self.assertRaises(InvalidRequest):
                runtime.act(key, "retry", credential=other["credential"])
            instance = runtime.open(key)
            journal = instance._journal(instance._snapshot())
            original = journal.read_bytes()
            pending = json.loads(original)
            pending["task"]["key"] = "乙"
            journal.write_text(json.dumps(pending))
            with self.assertRaises(InvalidRequest) as denied:
                runtime.act(key, "retry", credential=first["credential"])
            self.assertEqual(denied.exception.code, "identity.signature")
            journal.write_bytes(original)
            resumed = runtime.act(key, "retry", credential=first["credential"])
            self.assertEqual(resumed["result"], {"柜": "甲", "人": first["actor"]["actor_id"]})
            self.assertEqual([item["task_id"] for item in resumed["tasks"]], [right])
            result = runtime.act(key, "登记", task_id=right, credential=first["credential"], view_id=both["view_id"])
            self.assertEqual(result["result"]["柜"], "乙")
            self.assertIn("finish", result["actions"])
            first_page = runtime.read(key, "counted", limit=1)["detail"]
            self.assertEqual(first_page, {"items": [{"name": "甲"}], "next_offset": 1})
            tail = runtime.read(key, "counted", since=resumed["revision"])["detail"]
            self.assertEqual(tail, {"items": [{"name": "乙"}]})
            sealed = runtime.act(key, "finish", {"result": 2}, credential=first["credential"], view_id=result["view_id"])
            self.assertTrue(sealed["completed"])

    def issue(self, subject, *, expires=None):
        key = Ed25519PrivateKey.generate()
        cert = {"issuer": "lab", "subject": subject, "public_key": key.public_key().public_bytes_raw().hex(),
                "expires": int(time()) + 300 if expires is None else expires}
        handle = "k-" + secrets.token_hex(16)
        self.directory.mkdir(exist_ok=True)
        (self.directory / (handle + ".json")).write_text(json.dumps({
            "secret": key.private_bytes_raw().hex(), "certificate": cert,
            "attestation": self.authority.sign(canonical(cert).encode()).hex()}))
        return handle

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
        view = runtime.start("project/复核", {}, credential=first)
        key = view["instance_id"]
        self.assertNotIn("finish", view["actions"])
        runtime.act(key, "record", {"name": "稿", "value": "初版"}, credential=first, view_id=view["view_id"])
        same = runtime.read(key, credential=other)
        self.assertEqual(same["actor"], view["actor"])
        evidence = runtime.read(key, "proof/2")["detail"]
        self.assertNotIn("secret", evidence)
        roots = json.loads((self.home / "issuers.json").read_text())
        Signer(self.home, other, roots).verify_pending(evidence, roots, evidence["statement"])
        with self.assertRaises(InvalidRequest) as caught:
            runtime.act(key, "finish", {"result": 0}, credential=other, view_id=same["view_id"])
        self.assertEqual(caught.exception.code, "identity.same_subject")
        with self.assertRaises(InvalidRequest):
            runtime.read(key, credential=self.issue("陈", expires=1))
        self.authority = Ed25519PrivateKey.generate()
        (self.home / "issuers.json").write_text(json.dumps({"lab": self.authority.public_key().public_bytes_raw().hex()}))
        with self.assertRaises(InvalidRequest):
            runtime.read(key, credential=self.issue("陈"))
        view = runtime.read(key, credential=reviewer)
        claim = runtime.act(key, "@claim", credential=reviewer, view_id=view["view_id"])
        owner = runtime.read(key, credential=first)
        runtime.act(key, "@release", credential=first, view_id=owner["view_id"])
        with self.assertRaises(InvalidRequest):
            runtime.act(key, "finish", {"result": 1}, credential=reviewer, view_id=claim["view_id"])
        view = runtime.act(key, "@claim", credential=reviewer, view_id=runtime.read(key, credential=reviewer)["view_id"])
        self.assertTrue(runtime.act(key, "finish", {"result": 1}, credential=reviewer,
                                    view_id=view["view_id"])["completed"])
        proof = runtime.read(key, "replay", against={"name": "复核"})
        self.assertEqual(proof["status"], "compatible", proof)
