"""Read and validate per-project runtime settings without opening storage."""

from .kernel.errors import InvalidRequest
from .kernel.values import decode, plain


def check_fields(settings, fields, location):
    if not isinstance(settings, dict):
        raise InvalidRequest("expected an object", field=location)
    for name in settings:
        if name not in fields:
            raise InvalidRequest("unknown setting", field=f"{location}.{name}")


def merge_config(config, settings):
    check_fields(settings, config, "config")
    storage = settings.get("storage", {})
    check_fields(storage, config["storage"], "storage")
    if storage.get("backend", "auto") not in ("auto", "file", "sqlite"):
        raise InvalidRequest("expected auto, file or sqlite", field="storage.backend")
    path = storage.get("path", ".trellis/instances")
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        raise InvalidRequest("expected a nonempty path", field="storage.path")
    timeout = storage.get("timeout_ms", 5000)
    if type(timeout) is not int or not 0 <= timeout <= 2**31 - 1:
        raise InvalidRequest("expected 0 to 2147483647 milliseconds", field="storage.timeout_ms")
    config["storage"].update(storage)


def load_config(root, overrides):
    config = {"storage": {"backend": "auto", "path": ".trellis/instances", "timeout_ms": 5000}}
    path = root / ".trellis" / "config.json"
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
