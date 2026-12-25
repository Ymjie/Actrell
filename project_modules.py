"""User-approved architecture imports scoped to a canonical project root."""

import hashlib
import json
import os
import sys
from importlib import import_module
from importlib.machinery import ModuleSpec
from importlib.util import module_from_spec
from pathlib import Path
from tempfile import NamedTemporaryFile

from .kernel.errors import DeclarationError, InvalidState
from .kernel.values import decode


def project_key(root):
    return hashlib.sha256(os.fsencode(root)).hexdigest()


def trust_path(root):
    return Path.home() / ".trellis" / "trust" / f"{project_key(root)}.json"


def trust(root, modules):
    path = trust_path(root)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    record = {"project": str(root), "modules": modules}
    tmp = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with tmp:
            json.dump(record, tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def untrust(root):
    trust_path(root).unlink(missing_ok=True)


def trusted_modules(root, modules):
    if not modules:
        return []
    path = trust_path(root)
    try:
        record = decode(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except ValueError as error:
        raise InvalidState(f"invalid trust record: {path}") from error
    if (not isinstance(record, dict) or record.get("project") != str(root)
            or not isinstance(record.get("modules"), list)
            or not all(isinstance(name, str) for name in record["modules"])):
        raise InvalidState(f"invalid trust record: {path}")
    return [name for name in modules if name in record["modules"]]


def project_module(root, name):
    # A private parent package keeps relative imports and sys.modules keys project-local.
    package = "_trellis_project_" + project_key(root)
    if package not in sys.modules:
        spec = ModuleSpec(package, loader=None, is_package=True)
        spec.submodule_search_locations = [str(root)]
        sys.modules.setdefault(package, module_from_spec(spec))
    try:
        return import_module(f"{package}.{name}")
    except Exception as error:
        raise DeclarationError(f"cannot import project module {name}: {error}") from error
