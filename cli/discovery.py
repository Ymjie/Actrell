"""Describe the built-in architectures and this host's limits."""

from .. import __version__
from ..architectures import ARCHITECTURES, lookup, missing_features


def overview(host, *, brief=False):
    models = {}
    for name in ARCHITECTURES:
        model = lookup(name)
        info = {"title": model.title, "summary": model.summary, "features": model.features,
                "required_features": model.required_features, "missing": sorted(missing_features(model, host))}
        if not brief:
            info.update(version=model.version, cost=model.cost, limits=model.limits, roles=list(model.roles),
                        inputs={key: field.describe() for key, field in model.inputs.items()},
                        groups=sorted({spec.group for spec in model.commands.values() if not spec.internal}))
        models[name] = info
    default = host.project.default
    description = {"host": host.name, "allowed": sorted(host.allowed)}
    if not brief:
        description.update(trellis=__version__, trellis_api=host.api_version, **host.describe())
    return {**description, "architectures": models, "default_architecture": default if default in models else None}
