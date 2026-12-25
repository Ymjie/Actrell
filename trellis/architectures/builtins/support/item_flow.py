"""Expose a transition on a selected task or board item as one architecture action."""

from functools import wraps

from .... import action
from ....atoms import transitions
from .results import active


class ItemFlow:
    """Use the action name as the event for discovery, examples and execution."""

    def __init__(self, field, id_param, rules):
        self.field = field
        self.id_param = id_param
        self.rules = rules

    def eligible(self, state, event):
        rules = self.rules(state)
        return (item for item in state[self.field].values() if transitions.can(item, rules, event))

    def action(self, group, *, read_only=False, examples=None, **sample):
        def decorate(fn):
            event = fn.__name__

            def available(state):
                return active(state) and any(self.eligible(state, event))

            def example(state):
                item = next(self.eligible(state, event))
                return [{self.id_param: item[self.id_param], **sample}]

            @wraps(fn)
            def invoke(state, *args, **params):
                key = args[0] if args else params[self.id_param]
                item = state[self.field].get(key)
                if item is None:
                    raise ValueError(f"unknown {self.id_param}: {key}")
                rules = self.rules(state)
                if read_only:
                    if not transitions.can(item, rules, event):
                        raise ValueError(f"cannot {event} for {key}")
                else:
                    # A rejected action discards both the transition and the business edits.
                    transitions.apply(item, rules, event)
                return fn(state, *args, **params)

            return action(invoke, group=group, read_only=read_only, available=available,
                          examples=examples or example)

        return decorate
