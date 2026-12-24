"""Recoverable request failures with machine-readable context."""

from contextlib import contextmanager


class KernelError(ValueError):
    def __init__(self, message, *, action=None, index=None):
        super().__init__(message)
        self.action = action
        self.index = index

    def __str__(self):
        if self.index is not None:
            return f"{self.action}[{self.index}]: {super().__str__()}"
        return super().__str__()


class InvalidRequest(KernelError):
    def __init__(self, message, *, action=None, field=None, index=None):
        location = field or action or "request"
        super().__init__(f"{location}: {message}", action=action, index=index)
        self.field = field


class PermissionDenied(KernelError):
    """The identity or its capability ceiling does not allow this action."""


class InvalidState(KernelError):
    def __init__(self, message, *, action=None, stage=None, ref=None, status=None, index=None):
        super().__init__(message, action=action, index=index)
        self.stage = stage
        self.ref = ref
        self.status = status


class RevisionConflict(KernelError):
    def __init__(self, expected, current):
        super().__init__(f"stale work item revision, current: {current}")
        self.expected_revision = expected
        self.current_revision = current


class RequestConflict(KernelError):
    def __init__(self, request_id, kind, *, action=None):
        super().__init__(f"conflicting request ID or content: {kind}", action=action)
        self.request_id = request_id
        self.kind = kind


@contextmanager
def domain_errors(action):
    """Add the outer action and translate storage or injected dependency failures."""
    try:
        yield
    except KernelError as error:
        if error.action is None:
            error.action = action
        raise
    except (ValueError, OSError) as error:
        raise InvalidState(str(error), action=action) from error
