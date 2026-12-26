"""A combined atom example for a distribution without built-in architectures."""

from actrell import action
from actrell.atoms import collection, transitions

name = "sampling"
version = "1.0"
description = "收齐不同来源的读数后停机。"
instructions = "用 sample 登记读数，收齐后用 stop 停机并返回读数。"
used_atoms = (collection, transitions)


def enough(state):
    return collection.ready(state["readings"])


FLOW = {"running": {"stop": ("stopped", enough)}}


def initial_state(minimum: int = 2):
    return {**transitions.new("running"), "readings": collection.new(minimum=minimum, replace=True)}


def context(state):
    return {"status": state["status"], **collection.progress(state["readings"])}


@action(available=lambda state: state["status"] == "running")
def sample(state, source: str, value: int):
    """登记或更新一个来源的读数。"""
    return collection.put(state["readings"], source, value)


@action(available=lambda state: transitions.can(state, FLOW, "stop"))
def stop(state):
    """停机并封存本次读数。"""
    transitions.apply(state, FLOW, "stop")
    return collection.seal(state["readings"])


def advance(state, flow):
    flow.offer("sample", "登记读数或封存", flow.forms("sample", "stop"))


def completion(state):
    if state["status"] == "stopped":
        return collection.entries(state["readings"])
