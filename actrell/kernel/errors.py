"""Public errors for architecture definitions, requests and persisted instances."""


class KernelError(ValueError):
    """Base class for errors reported by the runtime."""


class DeclarationError(KernelError):
    """An architecture cannot be registered."""


class InvalidRequest(KernelError):
    def __init__(self, message, *, field=None):
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}" if field else message)


class InvalidState(KernelError):
    """The stored document, operation or proposed state is invalid."""


class StorageBusy(InvalidState):
    """The storage lock could not be acquired within the configured timeout."""


class RevisionConflict(KernelError):
    def __init__(self, expected, current):
        super().__init__(f"expected revision {expected}, found {current}")
        self.expected_revision = expected
        self.current_revision = current


class RequestConflict(KernelError):
    def __init__(self, request_id):
        super().__init__(f"request ID already used for a different call: {request_id}")
        self.request_id = request_id


class ConstraintViolation(InvalidRequest):
    """A deterministic rejection with an actionable field location."""

    def __init__(self, field, message):
        super().__init__(message, field=field)
