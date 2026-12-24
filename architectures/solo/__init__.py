"""当前会话独立实施并自检。"""

from pathlib import Path

driver = None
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
permissions = {"main": ["add-input",
          "publish",
          "evidence",
          "decide",
          "block",
          "cancel",
          "resume",
          "deliver",
          "transition",
          "finish",
          "native:get",
          "native:create",
          "native:bind",
          "native:complete"]}
actions = {}


def host_requirements(features):
    return set()
