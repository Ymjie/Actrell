"""Transactional host commands. Retrying a request precedes all live work guards."""

from contextlib import nullcontext

from .contracts import ExecutionOptions, parse
from .errors import InvalidRequest, InvalidState, RevisionConflict
from .idempotency import replay, signature
from .values import canonical, plain


def fingerprint(document, name, args):
    # The frozen form is retained after release and completion, including its defaults.
    if name == "submit" and args["control"] is None:
        for work in document["works"].values():
            if args["claim"] not in work.get("issued", []):
                continue
            forms = work["forms"]
            if args["selected"] is None and len(forms) == 1:
                args["selected"] = next(iter(forms))
            if isinstance(args["selected"], str) and args["selected"] in forms:
                args["values"] = parse(forms[args["selected"]]["fields"], args["values"])
            break
    return signature(name, args)


def write(instance, name, args, options, perform):
    if not isinstance(options, ExecutionOptions):
        raise InvalidRequest("expected ExecutionOptions")
    key = options.request_id
    scope = nullcontext() if options.check else instance._storage.transaction(instance.id)
    with scope as transaction:
        document = instance._read(transaction)
        revision = document["revision"]
        if key and not options.check:
            digest = fingerprint(document, name, plain(args))
            saved = replay(document, key, digest, transaction.receipt(key))
            if saved is not None:
                return {"instance_id": instance.id, "revision": saved["revision"], **saved["result"], "reused": True}
        if options.expected_revision is not None and options.expected_revision != revision:
            raise RevisionConflict(options.expected_revision, revision)
        if document["sealed"] is not None and name != "advance":
            raise InvalidState("instance permanently sealed")
        before = canonical(document)
        result = plain(perform(document))
        instance._architecture.check(document["state"])
        changed = canonical(plain(document)) != before
        if name == "advance":
            result["advanced"] = changed
        response = {"instance_id": instance.id, "revision": revision, **result}
        if options.check:
            if name == "advance":
                response["would_complete"] = response.pop("completed")
            return {**response, "check": True, "changed": changed}
        if changed and name != "memory":
            document["revision"] = revision + 1
            response["revision"] = document["revision"]
        receipt = None
        if key:
            receipt = {"signature": digest, "revision": document["revision"], "result": result}
            response["reused"] = False
        if changed or key:
            transaction.commit(key, receipt)
        return response
