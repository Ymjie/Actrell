"""Shared boundary for Python exceptions and CLI rejection receipts."""

from functools import wraps

from ..kernel.errors import KernelError
from .presenter import Presenter as Presenter


def public(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except KernelError as error:
            name = args[0] if args else kwargs.get("name")
            error.feedback = self._presenter.failure(error, method.__name__,
                                                     instance=getattr(self, "id", None), name=name)
            error.hint = error.feedback.get("hint")
            raise

    return call
