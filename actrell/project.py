"""Read and validate per-project runtime settings without opening storage."""

from importlib import import_module

from .kernel.errors import InvalidRequest
from .kernel.values import decode, plain


def builtin_modules():
    package = f"{__package__}.architectures"
    try:
        return import_module(f"{package}.registry").BUILTINS
    except ModuleNotFoundError as error:
        if error.name != package:
            raise
        return {}


def check_fields(settings, fields, location):
    if not isinstance(settings, dict):
        raise InvalidRequest("expected an object", field=location)
    for name in settings:
        if name not in fields:
            raise InvalidRequest("unknown setting", field=f"{location}.{name}")


def merge_storage(current, settings):
    check_fields(settings, current, "storage")
    current.update(settings)
    if current["backend"] not in ("auto", "file", "sqlite"):
        raise InvalidRequest("expected auto, file or sqlite", field="storage.backend")
    path = current["path"]
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        raise InvalidRequest("expected a nonempty path", field="storage.path")
    timeout = current["timeout_ms"]
    if type(timeout) is not int or not 0 <= timeout <= 2**31 - 1:
        raise InvalidRequest("expected 0 to 2147483647 milliseconds", field="storage.timeout_ms")


def merge_architectures(current, settings):
    check_fields(settings, current, "architectures")
    for field in ("builtins", "modules"):
        if field not in settings:
            continue
        names = settings[field]
        key = f"architectures.{field}"
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            raise InvalidRequest("expected a list of names", field=key)
        if len(set(names)) != len(names):
            raise InvalidRequest("duplicate name", field=key)
        for name in names:
            if field == "builtins" and name not in builtin_modules():
                raise InvalidRequest(f"unknown built-in architecture: {name}", field=key)
            if field == "modules" and not all(part.isidentifier() for part in name.split(".")):
                raise InvalidRequest(f"invalid module: {name}", field=key)
        current[field] = names

    defaults = settings.get("defaults", {})
    if not isinstance(defaults, dict):
        raise InvalidRequest("expected an object", field="architectures.defaults")
    for name, params in defaults.items():
        if not name.strip() or not isinstance(params, dict):
            raise InvalidRequest("expected architecture name and parameters", field="architectures.defaults")
        current["defaults"].setdefault(name, {}).update(params)


def merge_config(config, settings):
    check_fields(settings, config, "config")
    merge_storage(config["storage"], settings.get("storage", {}))
    merge_architectures(config["architectures"], settings.get("architectures", {}))


def load_config(root, overrides):
    config = {
        "storage": {"backend": "auto", "path": ".actrell/instances", "timeout_ms": 5000},
        "architectures": {"builtins": list(builtin_modules()), "modules": [], "defaults": {}},
    }
    path = root / ".actrell" / "config.json"
    try:
        contents = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        pass
    except UnicodeError as error:
        raise InvalidRequest(f"{path}: {error}") from error
    else:
        try:
            merge_config(config, decode(contents))
        except ValueError as error:
            raise InvalidRequest(f"{path}: {error}") from error
    if overrides is not None:
        try:
            settings = plain(overrides)
        except ValueError as error:
            raise InvalidRequest(str(error), field="config") from error
        merge_config(config, settings)
    return config
