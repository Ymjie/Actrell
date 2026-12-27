"""Public calls from independent holders against one instance."""

import json
import os
import secrets
from time import time
from unittest import skipUnless
from unittest.mock import patch

from actrell import InvalidRequest, Runtime
from actrell.kernel.values import canonical
from actrell.runtime.identity import Signer
from actrell.tools import call_tool
from . import IsolatedHome

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


LOCAL = {"goal": "核实", "participation": [{"actions": ["record", "finish"], "level": "local"}]}


class Participants(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.directory = self.home / "credentials"
        env = patch.dict(os.environ, ACTRELL_CREDENTIALS=str(self.directory))
        env.start()
        self.addCleanup(env.stop)
        self.runtime = Runtime(self.home / "project")

    def test_local_identity_and_replay(self):
        root = self.runtime.root
        view = self.runtime.start("project/核实", {}, definition=LOCAL)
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
        signer = Signer(self.home, first["credential"], {})
        signer.verify(event["statement"], bytes.fromhex(event["proof"]))
        with self.assertRaises(InvalidRequest):
            signer.verify(dict(event["statement"], view_id="other"), bytes.fromhex(event["proof"]))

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
                      {"actions": ["finish"], "level": "verified", "different_from": "record"}]}
        runtime = self.runtime
        with self.assertRaises(InvalidRequest):
            runtime.start("project/复核", {}, definition=definition)
        self.authority = Ed25519PrivateKey.generate()
        (self.home / "issuers.json").write_text(json.dumps({"lab": self.authority.public_key().public_bytes_raw().hex()}))
        first, other, reviewer = self.issue("李"), self.issue("李"), self.issue("陈")
        view = runtime.start("project/复核", {}, definition=definition, credential=first)
        key = view["instance_id"]
        self.assertNotIn("finish", view["actions"])
        runtime.act(key, "record", {"name": "稿", "value": "初版"}, credential=first, view_id=view["view_id"])
        same = runtime.read(key, credential=other)
        self.assertEqual(same["actor"], view["actor"])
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
        self.assertTrue(runtime.act(key, "finish", {"result": 1}, credential=reviewer,
                                    view_id=view["view_id"])["completed"])
