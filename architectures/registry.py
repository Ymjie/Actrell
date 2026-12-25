"""Built-in architecture modules in their default discovery order."""

from . import delegated_work, shared_work, solo, vote

BUILTINS = {module.name: module for module in (vote, solo, delegated_work, shared_work)}
