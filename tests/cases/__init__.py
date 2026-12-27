"""Isolate user libraries even for CLI subprocesses and spawned writers."""

import json
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def write_method(root, name, definition):
    from actrell.kernel.storage import PROJECT_DIR

    path = root / ".actrell" / PROJECT_DIR / "architectures" / (name.removeprefix("project/") + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(definition, ensure_ascii=False), encoding="utf-8")
    return path


def review_fixture(runtime, name, definition, inputs=None):
    """Supply synthetic host evidence for tests exercising other public operations."""
    info = runtime.architectures(name)
    key = runtime.compile(name, definition=definition, version=info["version"])["definition_id"]
    trials = []
    if info["code"] or definition.get("flow"):
        trial = runtime.start(name, inputs or {}, definition_id=key, trial=True)
        trials.append(trial["instance_id"])
    review = runtime.definitions(name, behavior=key)["usability"]
    runtime.definitions(name, review=key, report={
        "usability": {**dict.fromkeys(review, "fixture"), "cost": {**dict.fromkeys(review["cost"], 0), "calls": 1}},
        "reconstruction": definition["goal"], "differences": [], "trials": trials,
        "checks": [{"source": info["original"], "implementation": "fixture",
                    "scenario": "initial view", "result": "matched"}],
    })
    return key


def seal(instance, values, *, check=False):
    from actrell import ExecutionOptions

    options = ExecutionOptions(view_id=instance.read()["view_id"], check=check)
    return instance.act("finish", values, options=options)


class IsolatedHome(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.library = self.home / "architectures"
        env = patch.dict(os.environ, ACTRELL_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def install_fixture(self, name):
        from actrell import Runtime

        source = Path(__file__).resolve().parents[1] / "fixtures" / name
        shutil.copytree(source, self.library / name)
        runtime = Runtime(self.home)
        info = runtime.architectures("user/" + name)
        if info["has_code"]:
            runtime.trust(info["qualified_name"], version=info["version"])
