"""One request boundary for File, SQLite and injected instance stores."""

from contextlib import nullcontext
from uuid import uuid4

from ..catalog.definitions import read_json
from ..interaction.guidance import REPLAY
from ..kernel.contracts import ExecutionOptions
from ..kernel.errors import InvalidRequest, InvalidState, RevisionConflict
from ..kernel.idempotency import replay, signature
from ..kernel.payload import check_payload
from ..kernel.storage import check_snapshot
from ..kernel.values import plain
from .delivery import resolve_sources
from .identity import authenticate, enroll
from .session import Session, workspace
from .tasks import CONTROLS
from .views import locate, lookup, publish, recent_changes
from ..storage.atomic import write_json

DEFAULT = ExecutionOptions()


class Instance:
    def __init__(self, storage, instance_id, trust, directory, project=None, home=None):
        self.id = instance_id
        self.storage = storage
        self.trust = trust
        self.directory = directory
        self.project = str(project)
        self.home = home

    def _transaction(self, readonly=False):
        if self.id.startswith("t-"):
            return self.storage.transaction(self.id, readonly=readonly)
        return self.storage.transaction(self.id)

    def _snapshot(self, transaction=None):
        doc = transaction.snapshot if transaction else self.storage.read(self.id)
        check_snapshot(doc, self.id)
        return doc

    def _journal(self, doc):
        # SQLite releases its lock at COMMIT. Cleanup must never remove a
        # subsequent writer's recovery record, even if that writer has crashed.
        return self.directory.with_suffix(f".{doc['revision']}.pending")

    def read(self, ref=None, *, since=None, offset=0, limit=20, credential=None, view_id=None):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 200:
            raise InvalidRequest("expected offset >= 0 and limit 1..200")
        doc = self._snapshot()
        # Serialize views of private databases with writes to their kernel snapshot.
        scope = self._transaction(readonly=True) if doc["bundle"]["files"] else nullcontext()
        with scope as tx:
            if tx:
                doc = self._snapshot(tx)
                journal = self._journal(doc)
                if journal.is_file():
                    pending = read_json(journal)
                    signer = authenticate(self.home, doc, credential, [self.project, "recovery"])
                    actor = signer.actor if signer else None
                    if pending["actor"] != actor:
                        raise InvalidRequest("请由原提交者恢复", code="identity.retry")
                    result = {"instance_id": self.id, "revision": doc["revision"], "actions": {"retry": {}},
                              "interrupted": pending["action"]}
                    publish(self.project, self.directory, result, {"retry": pending["key"], "actor": actor})
                    return result
            if since is not None and (type(since) is not int or not 0 <= since <= doc["revision"]):
                raise InvalidRequest("invalid revision", field="since", current=doc["revision"])
            signer = authenticate(self.home, doc, credential, [self.project, "read", ref, since, offset, limit])
            with self.trust.extension(doc) as extension:
                session = Session(doc, extension, self.directory, actor=signer.actor if signer else None)
                if view_id:
                    entry = lookup(self.directory, view_id)
                    if entry and entry.get("actor") != (signer.actor if signer else None):
                        raise InvalidRequest("请使用本人的视图", code="identity.view", field="view_id")
                result = plain(session.view(full=since is None, ref=ref, since=since, offset=offset, limit=limit))
                if session.view_entry:
                    publish(self.project, self.directory, result, session.view_entry)
                return result

    def act(self, action, values=None, *, options=DEFAULT):
        return self._apply(action, values, options, maintenance=False)

    def maintain(self, action=None, values=None, *, options=DEFAULT):
        if action is None:
            with self._transaction(readonly=True) as tx:
                doc = self._snapshot(tx)
                signer = authenticate(self.home, doc, options.credential, [self.project, "maintenance"])
                with self.trust.extension(doc) as extension:
                    session = Session(doc, extension, self.directory, actor=signer.actor if signer else None)
                    return {"instance_id": self.id, "revision": doc["revision"],
                            "maintenance": session.maintenance() if doc["sealed"] is None else {}}
        return self._apply(action, values, options, maintenance=True)

    def _refresh(self, error, doc, baseline, session=None, actor=None):
        """Enrich a refusal under the same write lock, without retrying it."""
        if error.code not in ("view.expired", "revision.conflict", "intelligence.stale", "reference.stale",
                              "action.unavailable", "finish.incomplete", "claim.stale", "claim.required"):
            return
        details = error.violation["parameters"]
        details.update(instance_id=self.id, revision=doc["revision"])
        since = baseline["revision"] if baseline else None
        if since is None and isinstance(error, RevisionConflict) and not error.field:
            since = error.expected_revision
        if since is not None and 0 <= since < doc["revision"]:
            details["changes"] = recent_changes(doc, since)
        try:
            scope = self.trust.extension(doc) if session is None else nullcontext()
            with scope as extension:
                if session is None:
                    session = Session(doc, extension, self.directory, actor=actor)
                latest = session.view(full=not baseline or baseline["partial"], previous=baseline)
            if session.view_entry:
                publish(self.project, self.directory, latest, session.view_entry)
            details["latest"] = latest
        except (ValueError, OSError, ImportError):
            # Observation failures must not replace the underlying rejection.
            return

    def _join(self, doc, key, values, options):
        if values or options.credential or not any(row["level"] == "local" for row in doc["definition"]["participation"]):
            raise InvalidRequest("@join 用于申请新的本地身份，values 填空对象", code="identity.enrollment")
        if options.check:
            return {"accepted": True, "check": True, "instance_id": self.id, "revision": doc["revision"]}
        handle = enroll(self.home, self.id, key)
        signer = authenticate(self.home, doc, handle, [self.project, "@join", key])
        with self.trust.extension(doc) as extension:
            session = Session(doc, extension, self.directory, actor=signer.actor)
            result = session.view(full=True)
            publish(self.project, self.directory, result, session.view_entry)
        return {"accepted": True, "credential": handle, "request_id": key, **result}

    def _apply(self, action, values, options, *, maintenance):
        if not isinstance(action, str) or not action.strip() or not isinstance(options, ExecutionOptions):
            raise InvalidRequest("invalid action or options")
        values = {} if values is None else values
        check_payload(values, "values")
        check_payload(options.request_id, "request_id")
        if maintenance:
            key = signature("maintenance", [self.project, self.id, options.request_id or uuid4().hex])
        else:
            if options.request_id or locate(self.project, options.view_id) != self.id:
                raise InvalidRequest("请使用该实例的视图", field="view_id")
            key = signature("act", [self.project, self.id, options.view_id])
        digest = signature(["maintenance", action] if maintenance else action, values)
        with self._transaction(options.check) as tx:
            doc = self._snapshot(tx)
            journal = self._journal(doc)
            pending = read_json(journal) if journal.is_file() else None
            request = [self.project, self.id, key, digest, options.view_id,
                       options.expected_revision, options.check, options.task_id]
            signer = authenticate(self.home, doc, options.credential, request)
            actor = signer.actor if signer else None
            digest = signature("submission", [actor, request])
            baseline = lookup(self.directory, options.view_id)
            retry = action == "retry" and not maintenance
            if retry:
                if options.check or values or options.expected_revision is not None:
                    raise InvalidRequest("恢复操作只需传入视图和 retry", code="retry.unavailable")
                alias = key
                key = doc.get("recoveries", {}).get(alias) or (baseline or {}).get("retry")
                if not key:
                    raise InvalidRequest("请重新读取恢复视图", code="retry.unavailable")
            saved = tx.receipt(key)
            if saved is not None:
                if saved["result"].get("actor") != actor:
                    raise InvalidRequest("重放须由原提交者执行", code="identity.replay")
                if options.check:
                    raise InvalidRequest("该视图已提交，请读取最新进度", code="view.used")
                return {"accepted": True, **replay(doc, key, saved["signature"] if retry else digest, saved),
                        "hint": REPLAY}
            if pending and pending["actor"] != actor:
                raise InvalidRequest("恢复须由原提交者执行", code="identity.retry")
            if retry:
                if not pending or key != pending["key"]:
                    raise InvalidRequest("恢复请求已变化", code="retry.unavailable")
                doc.setdefault("recoveries", {})[alias] = key
                digest = pending["digest"]
            if pending and (pending["key"] != key or pending["digest"] != digest or options.check):
                raise InvalidState("pending request", code="request.pending", request_id=pending["key"])
            if doc["sealed"] is not None:
                raise InvalidState("sealed instance", code="instance.sealed")
            if pending:
                action = pending["action"]
                maintenance = pending["maintenance"]
                baseline = None
            elif not maintenance and (not baseline or "retry" in baseline):
                error = InvalidRequest("视图已过期，请核对当前进度", code="view.expired", field="view_id")
                if not options.check:
                    self._refresh(error, doc, None, actor=actor)
                raise error
            if baseline and baseline.get("actor") != actor:
                raise InvalidRequest("请使用本人的视图", code="identity.view", field="view_id")
            if options.expected_revision is not None and options.expected_revision != doc["revision"]:
                error = RevisionConflict(options.expected_revision, doc["revision"])
                if not (pending or maintenance or options.check):
                    self._refresh(error, doc, baseline, actor=actor)
                raise error
            if action == "@join" and "participation" in doc["definition"] and not maintenance:
                return self._join(doc, key, values, options)
            preview = options.check and doc["bundle"]["files"]
            scope = workspace(self.directory, True) if preview else nullcontext(self.directory)
            with scope as directory, self.trust.extension(doc) as extension:
                session = Session(doc, extension, directory, check=options.check, actor=actor)
                if pending:
                    session.observed_revision = pending.get("observed_revision")
                    if session.access:
                        session.access.task = pending.get("task")
                previous_phase = doc.get("phase")
                try:
                    params = pending["values"] if pending else session.prepare(
                        action, values, maintenance=maintenance, baseline=baseline, task_id=options.task_id)
                except InvalidRequest as error:
                    if not (maintenance or options.check):
                        self._refresh(error, doc, baseline, session)
                    raise
                task = session.access.task if session.access else None
                evidence = pending.get("evidence", {}) if pending else {}
                if signer:
                    original = evidence.get("statement", {})
                    statement = {"request": digest, "request_id": key, "instance_id": self.id,
                                 "revision": doc["revision"], "maintenance": maintenance,
                                 "values": signature(action, params), "observed": session.observed_revision,
                                 "view_id": original.get("view_id") if pending else options.view_id}
                    if task:
                        statement["task"] = task
                    source = original.get("source") if pending else session.access.source
                    if source:
                        statement["source"] = source
                    if pending:
                        signer.verify_pending(evidence, doc.get("issuers", {}), statement)
                    else:
                        evidence = {"actor": actor, "proof": signer.prove(statement), "statement": statement,
                                    **signer.attestation}
                # External effects cannot be rolled back by the kernel. Persist the validated
                # request before calling the author, including its original idempotency key.
                external = session.external(action) and not options.check
                if external and not pending:
                    write_json(journal, {"key": key, "digest": digest, "action": action, "values": params,
                                         "maintenance": maintenance, "observed_revision": session.observed_revision,
                                         "actor": actor, "evidence": evidence, "task": task})
                try:
                    outcome = session.apply(action, params, key, maintenance=maintenance)
                except (InvalidRequest, RevisionConflict) as error:
                    if external and isinstance(error, RevisionConflict):
                        raise  # Only InvalidRequest guarantees no external commit.
                    if external:
                        journal.unlink(missing_ok=True)
                    session.repair(error, values)
                    if not (maintenance or options.check):
                        self._refresh(error, doc, baseline, session)
                    raise
                if options.check:
                    preview_result = {"accepted": True, "check": True, "instance_id": self.id,
                                      "revision": doc["revision"], "would_complete": doc["sealed"] is not None,
                                      "result": outcome}
                    if previous_phase is not None:
                        preview_result["would_phase"] = doc["phase"]
                    return preview_result
                event = {"action": action, "request_id": key, **evidence}
                if task:
                    event["task_id"] = task["task_id"]
                    if action == "@claim":
                        event["claim_id"] = outcome["claim_id"]
                    elif "claim_id" in task:
                        event["claim_id"] = task["claim_id"]
                if action == "finish":
                    sources, _ = resolve_sources(doc)
                    if sources:
                        event["sources"] = {name: row["revision"] for name, row in sources.items()}
                if maintenance:
                    event["maintenance"] = True
                elif action == "record":
                    event.update(ref="record/" + params["name"], version=outcome["version"])
                elif previous_phase is not None and action != "finish" and not (session.access and action in CONTROLS):
                    event.update({"from": previous_phase, "to": doc["phase"], "values": params})
                if outcome and action != "record":
                    event["result"] = outcome
                doc["revision"] += 1
                doc["events"][str(doc["revision"])] = event
                if session.access:
                    session.access.task = None
                    if action not in CONTROLS:
                        session.sync_tasks()
                result = {"result": outcome} if outcome else {}
                if actor:
                    result["actor"] = actor
                if previous_phase is not None:
                    result["phase"] = doc["phase"]
                if doc["sealed"] is not None:
                    result.update(completed=True, delivery=doc["sealed"])
                receipt = {"accepted": True, "instance_id": self.id, "revision": doc["revision"],
                           "request_id": key, "reused": False, **result}
                try:
                    # Observe the same private database revision while still holding the lock.
                    full = options.full or not baseline or baseline["partial"]
                    receipt.update(plain(session.view(full=full, previous=None if full else baseline)))
                except (ValueError, OSError, ImportError) as error:
                    receipt["observation_error"] = str(error)
                tx.commit(key, {"signature": digest, "revision": doc["revision"], "result": result})
                if external:
                    journal.unlink(missing_ok=True)
                if session.view_entry and "observation_error" not in receipt:
                    try:
                        publish(self.project, self.directory, receipt, session.view_entry)
                    except (ValueError, OSError) as error:
                        receipt.pop("view_id", None)
                        receipt["observation_error"] = str(error)
                return receipt
