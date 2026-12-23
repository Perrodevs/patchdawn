"""Benchmark mechanics only. Live providers are exercised by evaluate_local.py."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.models.providers import Model
from tools import evaluate_local as ev


class Evaluation(unittest.TestCase):
    def test_controls_and_regression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            files = ev.fixture(root, 2)
            ev.controls(files, root)
            bad = ev.SOURCE.replace("unit + count", "unit * count").replace(
                "return 5", "return 6"
            )
            response = {"edits": [{"file": ev.NAME, "before": ev.SOURCE, "after": bad}]}
            with (
                patch.object(ev, "models", return_value=[Model().name]),
                patch.object(ev, "ask", return_value=response),
            ):
                self.assertEqual(ev.trial(Model(), files, root)["result"], "regression")
            self.assertEqual(files, ev.snapshot(root))

    def test_absent_model_is_not_an_inference(self):
        with (
            patch.object(ev, "models", return_value=[]),
            patch.object(ev, "ask") as ask,
        ):
            self.assertEqual(ev.trial(Model(), {}, None)["result"], "unavailable")
            ask.assert_not_called()
