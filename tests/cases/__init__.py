"""Isolate user libraries even for CLI subprocesses and spawned writers."""

import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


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
