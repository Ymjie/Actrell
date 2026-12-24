"""Native synchronization proposals and binding."""

from ..kernel.errors import InvalidState, PermissionDenied
from ..kernel.values import nonempty


def check_native(work, action):
    bound = work.data["native"]
    if action == "native:complete" and (work.data["status"] != "complete" or not bound):
        raise PermissionDenied("finish the work item and verify its native ID before syncing")
    if action == "native:create" and bound:
        raise InvalidState("native ID already bound")


def native(work_item, call):
    args = call.params
    action = call.action.partition(":")[2]
    state = work_item.data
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
    return work_item.response(operation={"action": action, "objective": work_item.data["outcome"]})
