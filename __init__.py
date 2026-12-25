"""Trellis — programmable architectures and persistent instances."""

from .kernel.contracts import ExecutionOptions
from .kernel.errors import (
    DeclarationError,
    InvalidRequest,
    InvalidState,
    KernelError,
    RequestConflict,
    RevisionConflict,
)
from .kernel.instance import Instance
from .kernel.interfaces import action, collect
from .runtime import Runtime

__version__ = "4.0.0"
__all__ = [
    "DeclarationError", "ExecutionOptions", "Instance", "InvalidRequest", "InvalidState",
    "KernelError", "RequestConflict", "RevisionConflict", "Runtime", "action", "collect",
]
