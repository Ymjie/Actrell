"""Isolate user libraries even for CLI subprocesses and spawned writers."""

import os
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
