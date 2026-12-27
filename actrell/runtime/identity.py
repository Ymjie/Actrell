"""Participant-side credentials and per-request proofs. Only public facts enter an instance."""

import hmac
import re
import secrets
from time import time

from ..catalog.libraries import user_home
from ..kernel.errors import InvalidRequest
from ..kernel.idempotency import signature
from ..kernel.storage import CONTRACT_VERSION
from ..kernel.values import canonical, decode
from ..storage.atomic import locked, write_json


def issuers(home):
    try:
        data = decode((home / "issuers.json").read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data:
            raise ValueError
        for name, key in data.items():
            if not name.strip() or not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
                raise ValueError
        return data
    except (OSError, ValueError) as error:
        raise InvalidRequest("verified 需要部署方在 ACTRELL_HOME/issuers.json 注册签发方公钥",
                             code="identity.issuer_required") from error


def wallet(home):
    return (home or user_home()) / "credentials"


def enroll(home, instance_id, request_id):
    directory = wallet(home)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Enrollment is private to the caller's wallet. Keep its replay index out of shared events.
    index = directory / ("join-" + signature(instance_id, request_id))
    with locked(index.with_suffix(".lock")):
        if index.exists():
            return decode(index.read_text(encoding="utf-8"))["credential"]
        handle = "k-" + secrets.token_hex(16)
        write_json(directory / (handle + ".json"), {"secret": secrets.token_hex(32)})
        write_json(index, {"credential": handle})
        return handle


def ed25519():
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519 as implementation
        from cryptography.exceptions import InvalidSignature
    except ImportError as error:
        raise InvalidRequest("verified 需要安装 cryptography", code="identity.sdk_required") from error
    return implementation, InvalidSignature


def certificate(data, roots, *, historical=False):
    implementation, invalid = ed25519()
    cert = data["certificate"]
    if not isinstance(cert, dict) or set(cert) != {"issuer", "subject", "public_key", "expires"}:
        raise ValueError
    issuer, subject = cert["issuer"], cert["subject"]
    if not isinstance(subject, str) or not subject.strip() or type(cert["expires"]) is not int:
        raise ValueError
    public = implementation.Ed25519PublicKey.from_public_bytes(bytes.fromhex(roots[issuer]))
    try:
        public.verify(bytes.fromhex(data["attestation"]), canonical(cert).encode())
    except invalid as error:
        raise ValueError from error
    if not historical and cert["expires"] <= time():
        raise InvalidRequest("请向签发方更新凭据", code="identity.expired")
    return {"level": "verified", "issuer": issuer, "subject": subject,
            "actor_id": "a-" + signature("subject", [issuer, subject])[:32]}


class Signer:
    def __init__(self, home, handle, roots):
        if not isinstance(handle, str) or not re.fullmatch(r"k-[0-9a-f]{32}", handle):
            raise InvalidRequest("请使用本人凭据引用", code="identity.credential", field="credential")
        path = wallet(home) / (handle + ".json")
        try:
            if path.is_symlink():
                raise ValueError
            data = decode(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError
            self._secret = bytes.fromhex(data["secret"])
            if len(self._secret) != 32:
                raise ValueError
            self.attestation = {}
            if "certificate" in data:
                self.actor = certificate(data, roots)
                self.attestation = {name: data[name] for name in ("certificate", "attestation")}
            else:
                self.actor = {"level": "local", "actor_id": "a-" + signature("local", self._secret.hex())[:32]}
        except InvalidRequest:
            raise
        except (ValueError, TypeError, KeyError, OSError) as error:
            raise InvalidRequest("凭据缺失、无效或签发方未获信任", field="credential",
                                 code="identity.credential") from error

    def prove(self, message):
        payload = canonical([f"actrell/{CONTRACT_VERSION}", self.actor, message]).encode()
        if not self.attestation:
            proof = hmac.digest(self._secret, payload, "sha256")
        else:
            implementation, _ = ed25519()
            key = implementation.Ed25519PrivateKey.from_private_bytes(self._secret)
            proof = key.sign(payload)
        self.verify(message, proof)
        return proof.hex()

    def verify(self, message, proof, *, original=None):
        payload = canonical([f"actrell/{CONTRACT_VERSION}", self.actor, message]).encode()
        if not self.attestation:
            if hmac.compare_digest(proof, hmac.digest(self._secret, payload, "sha256")):
                return
        else:
            implementation, invalid = ed25519()
            try:
                cert = original or self.attestation["certificate"]
                key = implementation.Ed25519PublicKey.from_public_bytes(bytes.fromhex(cert["public_key"]))
                key.verify(proof, payload)
                return
            except (invalid, ValueError):
                pass
        raise InvalidRequest("提交签名无效", code="identity.signature")

    def verify_pending(self, evidence, roots, statement):
        # The current credential was authenticated separately. A renewed credential
        # may belong to the same subject but have a different verification key.
        try:
            if evidence["actor"] != self.actor or canonical(evidence["statement"]) != canonical(statement):
                raise ValueError
            if self.attestation and certificate(evidence, roots, historical=True) != self.actor:
                raise ValueError
            self.verify(statement, bytes.fromhex(evidence["proof"]), original=evidence.get("certificate"))
        except (KeyError, TypeError, ValueError) as error:
            raise InvalidRequest("中断请求的原始署名核验失败", code="identity.signature") from error


def authenticate(home, doc, credential, message):
    if credential is None:
        return None
    if "participation" not in doc["definition"]:
        raise InvalidRequest("该架构未启用参与者", field="credential")
    signer = Signer(home, credential, doc.get("issuers", {}))
    signer.prove([doc["id"], message])
    return signer
