"""Public errors for architecture definitions, requests and persisted instances."""


class KernelError(ValueError):
    """Base class for errors reported by the runtime."""

    category = "unavailable"
    hint = "读取当前实例状态与可用操作后重试"


class DeclarationError(KernelError):
    """An architecture cannot be registered."""


class InvalidRequest(KernelError):
    category = "parameters"
    hint = "按契约和 template 修正指定字段"
    hints = {
        "permission": "核对当前授权、成员资格和独立性要求",
        "contract_conflict": "保留强制字段规格，只补充新字段",
        "revision_conflict": "读取当前对象版本，核对变更后重新提出",
        "stale_reference": "从 context 核对当前有效的成果引用及材料范围，必要时取消旧工作后重建",
        "judgment": "核对原文和缺失的保障，必要时由作者补充约束",
        "unavailable": "查询 context 中的 blockers、gaps 和 operations",
    }

    def __init__(self, message, *, field=None, category=None):
        if category:
            self.category = category
            self.hint = self.hints.get(category, self.hint)
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}" if field else message)


class InvalidState(KernelError):
    """The stored document, operation or proposed state is invalid."""


class StorageBusy(InvalidState):
    """The storage lock could not be acquired within the configured timeout."""


class RevisionConflict(KernelError):
    category = "revision_conflict"
    hint = "重新读取当前版本并核对变更"

    def __init__(self, expected, current):
        super().__init__(f"expected revision {expected}, found {current}")
        self.expected_revision = expected
        self.current_revision = current


class RequestConflict(KernelError):
    category = "request_conflict"
    hint = "同一请求键仅可重放相同参数"

    def __init__(self, request_id):
        super().__init__(f"request ID already used for a different call: {request_id}")
        self.request_id = request_id


class ConstraintViolation(InvalidRequest):
    """A deterministic rejection with an actionable field location."""

    category = "business_constraint"
    hint = "根据架构约束修正，失败的提交可用原领取重试"

    def __init__(self, field, message):
        super().__init__(message, field=field)
