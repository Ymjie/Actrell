"""Describe installed collaboration models without importing their drivers."""

from .. import __version__
from ..core.architectures import ARCHITECTURE_API
from ..core.declarations import API_VERSION


def overview(host, *, brief=False):
    models = host.project.summaries()
    for spec in models.values():
        needed = set(spec.get("requires", []))
        for feature in spec.get("required_features", []):
            needed.update(spec.get("feature_requires", {}).get(feature, []))
        spec["missing"] = sorted(needed - host.allowed)
    if brief:
        return {
            "host": host.name,
            "allowed": sorted(host.allowed),
            "default_architecture": host.project.default,
            "architectures": {
                key: {
                    field: spec[field]
                    for field in ("title", "summary", "features", "required_features", "missing")
                    if spec.get(field)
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
