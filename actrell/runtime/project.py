"""Read and validate per-project runtime settings without opening storage."""

from ..kernel.errors import InvalidRequest
from ..kernel.storage import PROJECT_DIR
from ..kernel.values import decode, plain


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


def merge_config(config, settings):
    check_fields(settings, config, "config")
    name = settings.get("architecture", config["architecture"])
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise InvalidRequest("expected a name", field="architecture")
    config["architecture"] = name
    merge_storage(config["storage"], settings.get("storage", {}))


def load_config(root, overrides):
    config = {
        "architecture": None,
        "storage": {"backend": "auto", "path": f".actrell/{PROJECT_DIR}/instances", "timeout_ms": 5000},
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
