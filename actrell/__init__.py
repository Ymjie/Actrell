"""Actrell — programmable architectures and persistent instances."""

import sys

if sys.version_info < (3, 10):
    raise ImportError("Actrell requires Python 3.10 or newer")

from .kernel.contracts import ExecutionOptions
from .kernel.errors import (
    ConstraintViolation,
    DeclarationError,
    InvalidRequest,
    InvalidState,
    KernelError,
    RequestConflict,
    RevisionConflict,
    StorageBusy,
)
from .kernel.instance import Instance
from .kernel.interfaces import action, collect
from .kernel.storage import Storage, Transaction
from .runtime import Runtime

__version__ = "5.0.0"
__all__ = [
    "ConstraintViolation", "DeclarationError", "ExecutionOptions", "Instance", "InvalidRequest", "InvalidState",
    "KernelError", "RequestConflict", "RevisionConflict", "Runtime", "Storage", "StorageBusy",
    "Transaction", "action", "collect",
]
