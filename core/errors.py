"""Recoverable request failures with machine-readable context."""


class KernelError(ValueError):
    def __init__(self, message, *, action=None):
        super().__init__(message)
        self.action = action


class InvalidRequest(KernelError):
    def __init__(self, message, *, action=None, field=None, index=None):
        location = action or "request"
        if index is not None:
            location += f"[{index}]"
        if field:
            location += f".{field}"
        super().__init__(f"{location}: {message}", action=action)
        self.field = field
        self.index = index


class PermissionDenied(KernelError):
    """The identity or its capability ceiling does not allow this action."""
