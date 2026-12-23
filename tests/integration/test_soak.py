"""A short run of the crash check. Use tools/soak.py for a long one."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.soak import CHECK, inspect, soak


class Soak(unittest.TestCase):
    def test_killed_sessions_recover(self):
        kills, changes = soak(60, 7, rounds=6, report=lambda text: None)
        self.assertEqual(kills, 6)
        self.assertGreater(changes, 0)

    def test_check_notices_damage(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        root = base / "project"
        root.mkdir()
        (root / "config.py").write_text("limit = 1\n")
        (root / "report.py").write_text("shown = 1\n")
        (root / "test_values.py").write_text(CHECK)
        self.assertEqual(inspect(root)[0], [])
        (root / "config.py").write_text("limit = 2\n")
        (root / "report.py").write_text("shown = ")
        (root / ".partial").write_text("")
        self.assertEqual(
            inspect(root)[0],
            [
                "config.py differs from its journal",
                "report.py incomplete",
                "report.py differs from its journal",
                "leftover files",
            ],
        )


if __name__ == "__main__":
    unittest.main()
