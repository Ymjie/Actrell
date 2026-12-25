"""当前会话独立实施并自检。"""

from pathlib import Path

from ...kernel import collect
from . import api
from .lib.work import attach, initialize, inputs, prepare_workspace, validate, verify
from .lib.acceptance import evaluate as assess
from .lib.context import context


def initial_state(settings, args):
    return {}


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
identities = {}
use_child_outputs = False


def host_requirements(features):
    return set()
