import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app as continuum
from continuum_code.memory import observations


class Infrastructure(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(
                os.environ,
                CONTINUUM_HOME=str(base / "data"),
                CONTINUUM_NODE_SECRET="not-for-metrics",
            )
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.s = continuum.Session(base)
        self.addCleanup(self.s.store.db.close)
        self.s.command(
            "/nodes add probe https://server.test/v1 key=CONTINUUM_NODE_SECRET"
        )
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.get = self.enterContext(
            patch(
                "continuum_code.integrations.nodes.node_transport.models",
                return_value=["test-agent"],
            )
        )
        self.sample = self.enterContext(
            patch(
                "continuum_code.integrations.nodes.node_agent.sample",
                return_value=["GPU temperature · 41.5 °C"],
            )
        )
        self.enterContext(
            patch("continuum_code.core.telemetry.gpu_percent", return_value=None)
        )
        self.enterContext(patch.dict(observations._stats, {}, clear=True))

    def test_default_passive_and_agent_approval(self):
        self.s.command("/monitor")
        self.get.assert_not_called()
        self.sample.assert_not_called()
        self.yes.return_value = False
        self.s.command("/monitor probe")
        self.sample.assert_not_called()
        self.yes.return_value = True
        self.s.command("/monitor probe")
        self.sample.assert_called_once()
        self.assertIn("41.5 °C", self.out.getvalue())
        self.s.command("/router local-only")
        with self.assertRaises(ValueError):
            self.s.command("/monitor probe")
        self.sample.assert_called_once()

    def test_benchmark_counts_and_privacy(self):
        self.s.history = [{"role": "user", "content": "private previous task"}]

        def respond(*args):
            self.assertEqual(observations.active(), 1)
            self.assertNotIn("private previous task", str(args))
            return {
                "choices": [{"message": {"content": '{"reply":"OK"}'}}],
                "usage": {"completion_tokens": 5},
            }

        with patch(
            "continuum_code.integrations.nodes.node_transport.chat", side_effect=respond
        ):
            self.s.command("/benchmark probe")
        self.assertEqual(observations.active(), 0)
        self.s.command("/monitor")
        self.assertIn("test-agent", self.out.getvalue())
        self.assertIn("tokens/s", self.out.getvalue())
        self.assertNotIn("not-for-metrics", self.out.getvalue())
        self.s.command("/nodes remove probe")
        self.assertFalse(observations._stats)

    def test_disconnected(self):
        self.get.side_effect = ValueError("disconnected")
        with self.assertRaises(ValueError):
            self.s.command("/nodes status probe")
        self.s.command("/monitor")
        self.assertIn("probe", self.out.getvalue())
        self.assertEqual(self.get.call_count, 1)

    def test_local_benchmark_denied(self):
        self.yes.return_value = False
        with patch("continuum_code.models.providers.ask") as ask:
            self.s.command("/benchmark")
        ask.assert_not_called()
