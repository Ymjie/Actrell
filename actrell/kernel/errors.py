"""Machine-readable diagnostics shared by operations and constraint hooks."""


def issue(code, ref=None, **parameters):
    data = {"code": code, "parameters": parameters}
    if ref is not None:
        data["ref"] = ref
    return data


class KernelError(ValueError):
    category = "unavailable"
    code = "runtime.unavailable"

    def __init__(self, message, *, field=None, category=None, code=None, ref=None, **parameters):
        self.category = category or self.category
        self.code = code or ("request." + category if category else self.code)
        self.field = field
        self.message = message
        self.violation = issue(self.code, ref, **parameters)
        self.violation["field"] = field or ""
        super().__init__(f"{field}: {message}" if field else message)


class DeclarationError(KernelError):
    code = "architecture.invalid"


class InvalidRequest(KernelError):
    category = "parameters"
    code = "request.invalid"


class InvalidState(KernelError):
    code = "state.invalid"


class StorageBusy(InvalidState):
    code = "storage.busy"


class RevisionConflict(KernelError):
    category = "revision_conflict"
    code = "revision.conflict"

    def __init__(self, expected, current, **details):
        super().__init__(f"expected revision {expected}, found {current}", expected=expected, current=current, **details)
        self.expected_revision = expected
        self.current_revision = current


class RequestConflict(KernelError):
    category = "request_conflict"
    code = "request.conflict"

    def __init__(self, request_id):
        super().__init__(f"request ID already used for a different call: {request_id}", request_id=request_id)
        self.request_id = request_id


class ConstraintViolation(InvalidRequest):
    category = "business_constraint"
    code = "constraint.rejected"

    def __init__(self, field, message):
        super().__init__(message, field=field)
