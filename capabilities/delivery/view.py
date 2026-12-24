from collections.abc import Mapping
from dataclasses import dataclass

from ..assembly.index import index


@dataclass(frozen=True, slots=True)
class Delivery:
    stage_id: str
    status: str
    refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Deliveries:
    required: bool
    deliveries: Mapping[str, Delivery]


def project(work):
    state = work.ext("delivery")
    items = state["deliveries"] if "delivery" in work.uses else {}

    def delivery(item):
        return Delivery(item["stage"], item["status"], tuple(item["files"]))

    return Deliveries(bool(state["delivery_dir"]), index(items, delivery))
