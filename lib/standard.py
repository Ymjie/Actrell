"""Individual command definitions shared by the built-in workflows."""

from ..kernel.errors import InvalidRequest, PermissionDenied
from . import acceptance, delivery, evidence, lifecycle, native_sync, provenance, status, tasks
from .commands import (
    ARGUMENT, BRIEF, FILE, FLAG, REQUIRED, SELECTION, STAGE, STRINGS, Command, Field, normalize_selection,
)


def get_context(work, call):
    args = call.params
    result = work.response(**work.model.context(work, brief=args["brief"]))
    return tasks.changes(args["since"], result, brief=args["brief"])


def validate_wait(action, params):
    if not 0 <= params["wait_bound"] <= 3600:
        raise InvalidRequest("binding timeout must be between 0 and 3600 seconds", action=action, field="wait_bound")


def validate_live(action, params):
    if params["live_session"] and params["no_live_sessions"]:
        raise InvalidRequest("cannot combine live sessions and no live sessions", action=action, field="live_session")


def check_publish(work, action):
    if work.assignment and not work.assignment["output_dir"]:
        raise PermissionDenied("read-only assignment")


def artifacts(work, call):
    return work.artifacts.view(call.params["ref"], brief=call.params["brief"])


def finish(work, call):
    return acceptance.finish(work, call, work.model.assess)


ACTIVATE = Command("create", None, {
    **STAGE, "outcome": REQUIRED, "architecture": Field(), "name": Field(), "reason": Field(),
    "workspace": Field(), "delivery_dir": Field(description="destination for accepted files"),
    "expect": Field(repeat=True, description="expected output name"), "constraint": STRINGS,
    "criterion": Field(repeat=True, description="condition to verify at acceptance"),
}, "create a persistent work item")
CONTEXT = Command("read", get_context, {
    "brief": FLAG, "wait_bound": Field("number", default=0, description="seconds to wait for binding"),
    "since": Field("object", description="previous member context"),
}, "show current duties and available actions", public=True, validate=validate_wait)
STATUS = Command("read", status.status, {"brief": BRIEF, **SELECTION}, "inspect progress and acceptance",
                 public=True, history=True, validate=normalize_selection)
TRANSITION = Command("write", lifecycle.transition, {
    **STAGE, "architecture": REQUIRED, "name": REQUIRED, "reason": REQUIRED, "carry": STRINGS,
}, "seal this stage and start another architecture", required_options=("expected_revision", "request_id"))
RESUME = Command("write", lifecycle.resume, {"live_session": STRINGS, "no_live_sessions": FLAG},
                 "reconcile active sessions and pending work", any_status=True, validate=validate_live)
BLOCK = Command("write", lifecycle.manage, {"reason": ARGUMENT}, "pause work with a reason")
CANCEL = Command("write", lifecycle.manage, {"reason": ARGUMENT}, "cancel work with a reason", recovery=True)
DECIDE = Command("write", lifecycle.manage, {"reason": ARGUMENT}, "record a decision")
ARTIFACTS = Command("read", artifacts, {"brief": BRIEF, "ref": STRINGS}, "inspect accessible versions", public=True)
ADD_INPUT = Command("write", provenance.register, FILE, "register original files",
                    feature="local-files", normalize_row=provenance.normalize)
PUBLISH = Command("write", provenance.register, {**FILE, "sources": Field(repeat=True, item_name="source")},
                  "register output versions and sources", feature="local-files", guard=check_publish,
                  normalize_row=provenance.normalize)
EVIDENCE = Command("write", evidence.register, {
    "criterion": Field(positional=True), "basis": REQUIRED, "refs": Field(repeat=True, item_name="ref"),
    "receipt": Field(),
}, "register supporting evidence", normalize_row=evidence.normalize)
DELIVER = Command("write", delivery.reserve, {
    "ref": Field(required=True, repeat=True, description="version reference, optionally REF=RELATIVE_PATH"),
    "batch_dir": Field(description="child directory for this batch"),
}, "copy approved versions into a new directory", required_options=("request_id",),
    feature="local-files", guard=delivery.check_delivery)
FINISH = Command("write", finish, SELECTION, "check acceptance and complete the work item", validate=normalize_selection)
NATIVE_BIND = Command("write", native_sync.native, {"id": REQUIRED}, "record the native ID", feature="native-sync")
NATIVE_COMPLETE = Command("proposal", native_sync.native, {"id": REQUIRED}, "request completion of the bound objective",
                          feature="native-sync", any_status=True, guard=native_sync.check_native)
NATIVE_CREATE = Command("proposal", native_sync.native, {}, "create a native objective", feature="native-sync",
                        guard=native_sync.check_native)
NATIVE_GET = Command("proposal", native_sync.native, {}, "inspect the native objective", feature="native-sync",
                     any_status=True)
