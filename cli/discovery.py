"""Describe installed collaboration models without importing their drivers."""

from .. import __version__
from ..core.declarations import API_VERSION


def overview(host, *, brief=False):
    models = host.project.summaries()
    for spec in models.values():
        needed = set(spec.get("requires", []))
        for feature in spec.get("required_features", []):
            needed.update(spec.get("feature_requires", {}).get(feature, []))
        spec["missing"] = sorted(needed - host.available)
    if brief:
        return {
            "host": host.name,
            "available": sorted(host.available),
            "unconfirmed": sorted(host.allowed - host.available),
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
        **host.describe(),
        "architectures": models,
        "default_architecture": host.project.default,
    }
