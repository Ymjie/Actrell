"""Architecture imports scoped to a canonical project root."""

import hashlib
import os
import sys
from importlib import import_module
from importlib.machinery import ModuleSpec
from importlib.util import module_from_spec

from .kernel.errors import DeclarationError


def project_key(root):
    return hashlib.sha256(os.fsencode(root)).hexdigest()


def project_module(root, name):
    # A private parent package keeps relative imports and sys.modules keys project-local.
    package = "_actrell_project_" + project_key(root)
    if package not in sys.modules:
        spec = ModuleSpec(package, loader=None, is_package=True)
        spec.submodule_search_locations = [str(root)]
        sys.modules.setdefault(package, module_from_spec(spec))
    try:
        return import_module(f"{package}.{name}")
    except Exception as error:
        raise DeclarationError(f"cannot import project module {name}: {error}") from error
