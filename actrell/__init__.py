"""Actrell — programmable architectures and persistent instances."""

import sys

if sys.version_info < (3, 10):
    raise ImportError("Actrell requires Python 3.10 or newer")

from .runtime.instance import Instance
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
from .kernel.storage import Storage, Transaction, header as instance_header
from .runtime import Runtime
from .interaction import failure

__version__ = "9.5.0"
__all__ = [
    "ConstraintViolation",
    "DeclarationError",
    "ExecutionOptions",
    "Instance",
    "InvalidRequest",
    "InvalidState",
    "KernelError",
    "RequestConflict",
    "RevisionConflict",
    "Runtime",
    "Storage",
    "StorageBusy",
    "Transaction",
    "instance_header",
    "failure",
]
