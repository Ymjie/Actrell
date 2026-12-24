"""Native synchronization proposals and binding."""

from ...kernel.capabilities import Capability
from ...kernel.errors import InvalidState, PermissionDenied
from ...kernel.schema import Access, ActionSpec
from ...kernel.values import nonempty
from ..assembly.fields import REQUIRED


def check_native(work, action):
    bound = work.ext("native_sync")["native"]
    if action == "native:complete" and (work.data["status"] != "complete" or not bound):
        raise PermissionDenied("finish the work item and verify its native ID before syncing")
    if action == "native:create" and bound:
        raise InvalidState("native ID already bound")


def native(work_item, call):
    args = call.params
    action = call.action.partition(":")[2]
    state = work_item.ext("native_sync")
    if work_item.assignment:
        raise ValueError("main session only")
    if action == "bind":
        if state["native"] and state["native"] != args["id"]:
            raise ValueError("native ID already bound")
        if not state["native"]:
            state["native"] = nonempty(args["id"])
            work_item.changed("native-bound")
        return work_item.response(native=state["native"])
    if action == "complete" and (
        not state["native"] or work_item.data["status"] != "complete" or args["id"] != state["native"]
    ):
        raise ValueError("finish the work item and verify its native ID before syncing")
    if action == "create":
        if state["native"]:
            raise ValueError("native ID already bound")
    return work_item.response(operation={"action": action, "objective": work_item.ext("delegation")["outcome"]})


NATIVE_SYNC = Capability(
    "native_sync",
    actions={
        "native:bind": ActionSpec("write", native, {"id": REQUIRED},
                                  description="record the native ID",
                                  access=Access(feature="native-sync", primary=True)),
        "native:complete": ActionSpec("proposal", native, {"id": REQUIRED},
                                      description="request completion of the bound objective",
                                      access=Access(feature="native-sync", primary=True, any_status=True, guard=check_native)),
        "native:create": ActionSpec("proposal", native, {},
                                    description="create a native objective",
                                    access=Access(feature="native-sync", primary=True, guard=check_native)),
        "native:get": ActionSpec("proposal", native, {},
                                 description="inspect the native objective",
                                 access=Access(feature="native-sync", primary=True, any_status=True)),
    },
    initial=lambda start: {"native": None},
)
