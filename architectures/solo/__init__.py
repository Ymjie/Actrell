"""当前会话独立实施并自检。"""

from pathlib import Path

from ...kernel import collect
from . import api
from .lib.acceptance import evaluate as assess
from .lib.context import context
from .lib.work import attach, initial_state, inputs, prepare_workspace, validate, verify

__all__ = [
    "name", "title", "summary", "version", "cost", "limits", "features", "required_features", "roles",
    "host_requirements", "inputs", "initial_state", "validate", "context", "commands",
    "attach", "verify", "prepare_workspace", "assess",
]

commands = collect(api)

root = Path(__file__).parent
name = "solo"
title = "单会话"
summary = "当前会话独立实施并自检。"
version = "3.0"
cost = "单会话"
limits = "只支持自检"
features = []
required_features = []
roles = {}


def host_requirements(features):
    return set()
