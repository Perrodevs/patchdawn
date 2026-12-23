import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app as continuum
from continuum_code.memory.context_window import Budget
from continuum_code.models import model_router, providers


class Router(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.a = self.session(base / "a")
        self.b = self.session(base / "b")
        self.enterContext(patch("continuum_code.core.app.yes", return_value=True))
        self.get = self.enterContext(
            patch(
                "continuum_code.integrations.nodes.node_transport.models",
                return_value=["remote"],
            )
        )
        self.local = self.enterContext(
            patch("continuum_code.models.providers.models", return_value=[])
        )
        self.a.command(
            "/nodes add gpu https://example.test/v1 reasoning=on tools=on cost=2 ram=4096"
        )

    def session(self, root):
        root.mkdir(exist_ok=True)
        session = continuum.Session(root)
        self.addCleanup(session.store.db.close)
        return session

    def test_project_only_and_block(self):
        self.a.command("/nodes connect gpu")
        self.a.command("/router local-only")
        self.assertFalse(self.a.connected)
        self.assertIn(self.a.model.provider, providers.LOCAL)
        self.assertEqual(model_router.policy(self.session(self.a.root)), "local-only")
        self.assertEqual(model_router.policy(self.b), "manual")
        for arg in ("connect", "benchmark", "models", "status"):
            with self.assertRaisesRegex(ValueError, "local-only"):
                self.a.command("/nodes " + arg + " gpu")
        self.get.assert_called_once()
        with self.assertRaises(ValueError):
            self.a.run("Hello")

    def test_auto_only_previously_connected_requires_prompt(self):
        self.a.command("/router auto")
        with self.assertRaises(ValueError):
            self.a.command("/router preview hello")
        self.get.assert_not_called()
        self.a.command("/nodes connect gpu")
        self.a.command("/router prefer")
        self.a.command("/router preview explain this")
        self.get.assert_called_once()
        with (
            patch(
                "continuum_code.terminal.console_view.approval", return_value="n"
            ) as deny,
            patch("continuum_code.integrations.nodes.node_transport.chat") as chat,
        ):
            self.a.command("Please explain the tradeoffs.")
        deny.assert_called_once()
        chat.assert_not_called()
        self.assertIn(self.a.model.provider, providers.LOCAL)
        self.a.command("/router clear")
        self.assertIsNone(self.a.route_preference)

    def test_restoration_and_exhaustion(self):
        self.a.command("/router economy")
        self.local.side_effect = lambda p: ["tiny"] if p == "Ollama" else []
        original = self.a.model
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            self.assertRaisesRegex(ValueError, "test error"),
            model_router.routed(self.a, "Hi", None),
        ):
            self.assertEqual(self.a.model.name, "tiny")
            raise ValueError("test error")
        self.assertEqual(original, self.a.model)
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            self.assertRaises(ValueError),
        ):
            self.a.command("/router preview " + "a" * 10000)

    def test_stale_registration_and_failed_probe(self):
        self.a.command("/nodes connect gpu")
        self.a.command("/router auto")
        self.b.command("/nodes remove gpu")
        with self.assertRaises(ValueError):
            self.a.command("/router preview hello")
        self.a.command("/nodes add gpu https://example.test/v1")
        self.a.command("/nodes connect gpu")
        self.get.side_effect = ValueError("offline")
        with self.assertRaises(ValueError):
            self.a.command("/nodes status gpu")
        self.assertFalse(self.a.connected)
