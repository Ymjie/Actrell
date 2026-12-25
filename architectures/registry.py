"""The modules registered by default in every runtime."""

from . import delegated_work, shared_work, solo, vote

BUILTINS = (vote, solo, delegated_work, shared_work)
