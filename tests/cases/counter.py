"""A single-file architecture with no Actrell dependencies beyond @action."""

from actrell import action

name = "counter"
version = "1.0"
description = "维护一个计数器。"


def initial_state(value: int = 0):
    return {"value": value}


@action
def increment(state, amount: int = 1):
    """增加计数。"""
    state["value"] += amount
    return state["value"]


@action(read_only=True)
def read(state):
    """读取计数。"""
    return state["value"]


def context(state):
    return state


def advance(state, flow):
    flow.offer("count", "增加计数", flow.forms("increment"))


def proposals(state):
    return {"test": {"description": "动态工作"}}
