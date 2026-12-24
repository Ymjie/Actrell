"""Delivery declarations. File operations load only when needed."""

from . import view
from ...kernel.capabilities import Capability
from ...kernel.errors import InvalidState
from ...kernel.schema import Access, ActionSpec, Field


def check_delivery(work, action):
    if not work.ext("delivery")["delivery_dir"]:
        raise InvalidState("missing delivery directory")


def reserve(work, args):
    from . import transactions

    return transactions.reserve(work, args)


def commit(work, args, result):
    from . import transactions

    return transactions.commit(work, args, result)


def replay(work, action, result, key):
    from . import transactions

    return transactions.replay(work, key)


def signed_status(work_item, args, info, resume):
    signed = work_item.ext("delivery").get("delivery_ids", [])
    if signed:
        from . import transactions

        receipts = {key: work_item.ext("delivery")["deliveries"][key] for key in signed}
        if not resume and args["brief"] and not (args["deliver"] or args["delivery"]):
            info["delivery_ids"] = signed
            batches = {
                key: {
                    "directory": receipt["directory"],
                    "files": {
                        ref: {"path": item["path"], "digest": item["digest"]} for ref, item in receipt["files"].items()
                    },
                }
                for key, receipt in receipts.items()
            }
            if len(signed) == 1:
                receipt = batches[signed[0]]
                info["delivery"] = signed[0]
                info["delivery_dir"] = receipt["directory"]
                info["delivered_files"] = receipt["files"]
            else:
                info["delivery_batches"] = batches
        elif resume or not args["brief"]:
            info["delivery_ids"] = signed
        info["delivery_issues"] = [
            issue for receipt in receipts.values() for issue in transactions.verify(work_item, receipt)
        ]
        if work_item.artifacts.stale(work_item.ext("delivery")["deliver"]):
            info["delivery_issues"].append("delivery sources are stale")


DELIVERY = Capability(
    "delivery",
    project=view.project,
    actions={
        "deliver": ActionSpec(
            "write", reserve, {
                "ref": Field(required=True, repeat=True, description="version reference, optionally REF=RELATIVE_PATH"),
                "batch_dir": Field(description="child directory for this batch"),
            }, description="copy approved versions into a new directory",
            required_options=("request_id",), commit=commit, replay=replay, before=True,
            access=Access(use="delivery", feature="local-files", primary=True, guard=check_delivery),
        ),
    },
    initial=lambda start: {"delivery_dir": start.destination, "deliveries": {}},
)
