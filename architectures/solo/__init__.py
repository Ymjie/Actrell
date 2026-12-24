"""当前会话独立实施并自检。"""

from pathlib import Path

from .workflow import assess, commands, context, permissions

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
initial_state = dict


def host_requirements(features):
    return set()
