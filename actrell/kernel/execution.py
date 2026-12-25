"""Evaluate a single action against an isolated snapshot."""

from contextlib import nullcontext

from .contracts import ExecutionOptions, parse
from .errors import InvalidRequest, InvalidState, RevisionConflict
from .idempotency import replay, signature
from .values import canonical, plain


def evaluate(model, document, spec, arguments):
    # The freshly decoded document belongs to this call. Discarding it rolls back all changes.
    state = document["state"]
    name = spec.metadata["name"]
    if not spec.available(state):
        raise InvalidState(f"action unavailable: {name}")
    before = canonical(state)
    result = plain(spec.function(state, **arguments))
    proposed = plain(state)
    changed = canonical(proposed) != before
    if spec.metadata["read_only"] and changed:
        raise InvalidState(f"read-only action modified state: {name}")
    if changed:
        model.check(proposed)
        document["state"] = proposed
    return result, changed


def execute(instance, name, params, options):
    if not isinstance(options, ExecutionOptions):
        raise InvalidRequest("expected ExecutionOptions")
    spec = instance._architecture.action(name)
    read_only = spec.metadata["read_only"]
    if read_only and (options.check or options.request_id is not None):
        raise InvalidRequest("check and request_id require a write action")
    arguments = parse(spec.metadata["params"], params)
    key = options.request_id
    fingerprint = signature(name, arguments) if key else None
    scope = nullcontext() if read_only or options.check else instance._storage.transaction(instance.id)
    with scope as transaction:
        document = instance._read(transaction)
        revision = document["revision"]
        if key and not options.check:
            saved = replay(document, key, fingerprint, transaction.receipt(key))
            if saved is not None:
                return saved
        if options.expected_revision is not None and options.expected_revision != revision:
            raise RevisionConflict(options.expected_revision, revision)

        result, changed = evaluate(instance._architecture, document, spec, arguments)
        response = {"instance_id": instance.id, "revision": revision, "result": result}
        if options.check:
            return {**response, "check": True, "changed": changed}
        if changed:
            document["revision"] = revision + 1
            response["revision"] = document["revision"]
        receipt = None
        if key:
            receipt = {
                "signature": fingerprint, "revision": document["revision"], "result": result,
            }
            response["reused"] = False
        if changed or key:
            transaction.commit(key, receipt)
        return response
