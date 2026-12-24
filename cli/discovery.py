"""Describe installed collaboration models without importing their drivers."""

from .. import __version__
from ..capabilities.architectures import ARCHITECTURE_API
from ..kernel.declarations import API_VERSION
from ..catalog.project import missing_features


def overview(host, *, brief=False):
    models = host.project.summaries(include_incompatible=not brief)
    for spec in models.values():
        spec["missing"] = sorted(missing_features(spec, host))
    if brief:
        return {
            "host": host.name,
            "allowed": sorted(host.allowed),
            "default_architecture": host.project.default if host.project.default in models else None,
            "architectures": {
                key: {
                    field: spec[field]
                    for field in ("title", "summary", "features", "required_features", "uses", "missing")
                    if field == "uses" or spec.get(field)
                }
                for key, spec in models.items()
            },
        }
    return {
        "trellis": __version__,
        "trellis_api": API_VERSION,
        "architecture_api": ARCHITECTURE_API,
        **host.describe(),
        "architectures": models,
        "default_architecture": host.project.default,
    }
