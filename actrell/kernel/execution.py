"""Transactional host commands. Retrying a request precedes all live work guards."""

from contextlib import nullcontext

from . import facts, obligations
from .contracts import ExecutionOptions, parse, retained_fields
from .errors import InvalidRequest, InvalidState, KernelError, RevisionConflict
from .idempotency import replay, signature
from .payload import check_payload
from .storage import CONTRACT_VERSION, check_snapshot
from .values import canonical, decode, plain
from .work import Flow


def fingerprint(document, name, args):
    if name == "submit" and args["control"] is None:
        for work in document["works"].values():
            if args["claim"] in work.get("issued", []):
                args["values"] = parse(work["submission"], args["values"])
                break
    return signature(name, args)


def write(storage, instance_id, name, args, options, perform, load_hooks):
    if not isinstance(options, ExecutionOptions):
        raise InvalidRequest("expected ExecutionOptions")
    key = options.request_id
    check_payload(key, "request_id")
    check_payload(args, "proposal" if name == "propose" else name)
    # A preview operates on a detached snapshot, outside all writer side effects.
    scope = nullcontext() if options.check else storage.transaction(instance_id)
    with scope as transaction:
        document = plain(storage.read(instance_id)) if options.check else transaction.snapshot
        check_snapshot(document, instance_id)
        revision = document["revision"]
        if key and not options.check:
            request = plain(args)
            existing = transaction.receipt(key)
            if existing is not None:
                saved = replay(document, key, fingerprint(document, name, request), existing)
                response = {"accepted": True, "instance_id": instance_id, "contract_version": CONTRACT_VERSION,
                            "revision": saved["revision"], **saved["result"], "reused": True}
                return facts.linked_results(document, response)
        if document["sealed"] is not None and name != "advance":
            raise InvalidState("instance permanently sealed", code="instance.sealed", current=revision)
        if options.expected_revision is not None and options.expected_revision != revision:
            raise RevisionConflict(options.expected_revision, revision)
        before = canonical(document)
        if name == "memory":
            result = plain(perform(document))
        else:
            previous = plain(document["state"])
            with load_hooks(document) as hooks:
                flow = Flow(document, hooks)
                try:
                    result = plain(perform(flow))
                except KernelError as error:
                    if error.code == "payload.too_large":
                        raise
                    params = error.violation["parameters"]
                    if name == "propose" and isinstance(error, InvalidRequest):
                        # The rejected draft can already contain a new object or version.
                        facts.repair(Flow(decode(before), hooks), error, args)
                    if name == "submit":
                        for work in flow.works.values():
                            if args["claim"] in work.get("issued", []):
                                params["work_id"] = work["work_id"]
                                if work.get("claim") == args["claim"] and args["control"] is None:
                                    params["fields"] = work["submission"]
                                    params["retained"] = retained_fields(
                                        work["submission"], args["values"], error,
                                        lambda ref: flow.current(ref, work["assignment"]))
                                break
                    raise
                obligations.refresh(flow)
                hooks.call("validate_state", document, before=previous, change=flow.change,
                           business_before=flow.business_before)
                if name == "submit" and not options.check:
                    facts.after_submission(flow, result)
        changed = canonical(plain(document)) != before
        if name == "advance":
            result["advanced"] = changed
        response = {"accepted": True, "instance_id": instance_id, "contract_version": CONTRACT_VERSION,
                    "revision": revision, **result}
        if options.check:
            if name == "advance":
                response["would_complete"] = response.pop("completed")
            return {**response, "check": True, "changed": changed}
        if changed and name != "memory":
            document["revision"] = revision + 1
            response["revision"] = document["revision"]
        receipt = None
        if key:
            digest = fingerprint(document, name, request)
            receipt = {"signature": digest, "revision": document["revision"], "result": result}
            response["reused"] = False
        if changed or key:
            transaction.commit(key, receipt)
        return facts.linked_results(document, response)
