"""The main session implements, documents, checks and signs its own work."""

from ...lib import acceptance, standard
from ...lib.context import context as task_context


def initial_state(settings):
    return {}


def context(work, *, brief=False):
    return task_context(work, brief=brief)


def assess(work, selection):
    return acceptance.evaluate(work, selection)


commands = {
    "context": standard.CONTEXT,
    "status": standard.STATUS,
    "add-input": standard.ADD_INPUT,
    "artifacts": standard.ARTIFACTS,
    "publish": standard.PUBLISH,
    "evidence": standard.EVIDENCE,
    "deliver": standard.DELIVER,
    "finish": standard.FINISH,
    "transition": standard.TRANSITION,
    "decide": standard.DECIDE,
    "block": standard.BLOCK,
    "cancel": standard.CANCEL,
    "resume": standard.RESUME,
    "native:get": standard.NATIVE_GET,
    "native:create": standard.NATIVE_CREATE,
    "native:bind": standard.NATIVE_BIND,
    "native:complete": standard.NATIVE_COMPLETE,
}

permissions = {"main": tuple(name for name, spec in commands.items() if not spec.public)}
