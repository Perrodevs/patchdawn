"""Node workflow with the real command dispatcher and an isolated store."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app as continuum
from continuum_code.integrations.nodes import node_registry, nodes
from continuum_code.models import providers


class NodeWorkflow(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(
                os.environ,
                CONTINUUM_HOME=str(root / "private"),
                CONTINUUM_NODE_LAB="private-key-for-test",
            )
        )
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        self.s = continuum.Session(root)
        self.addCleanup(self.s.store.db.close)
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.get = self.enterContext(
            patch(
                "continuum_code.integrations.nodes.node_transport.models",
                return_value=["alpha"],
            )
        )
        self.chat = self.enterContext(
            patch(
                "continuum_code.integrations.nodes.node_transport.chat",
                return_value={
                    "choices": [
                        {"message": {"content": '{"reply":"OK","edits":[],"read":""}'}}
                    ]
                },
            )
        )
        self.s.command(
            "/nodes add lab https://example.test/v1 key=CONTINUUM_NODE_LAB context=12288"
        )
        self.get.assert_not_called()

    def test_selector_and_approval(self):
        with patch(
            "continuum_code.terminal.console_view.ask",
            return_value=str(len(providers.LOCAL) + len(providers.CLOUD) + 1),
        ):
            self.s.command("/provider")
        self.assertEqual(self.s.model.provider, "node:lab")
        self.assertEqual(providers.Budget.for_model(self.s.model).window, 12288)
        self.s.command("/model")
        self.assertEqual(self.get.call_count, 2)
        with (
            patch("continuum_code.terminal.console_view.approval", return_value="n"),
            self.assertRaises(PermissionError),
        ):
            providers.propose(self.s.model, {}, [], "test")
        self.chat.assert_not_called()
        with patch("continuum_code.terminal.console_view.approval", return_value="y"):
            providers.propose(
                self.s.model,
                {"file": "project-only-data"},
                [],
                "test private-key-for-test",
                decisions=["do not include"],
            )
        prompt = str(self.chat.call_args)
        self.assertNotIn("project-only-data", prompt)
        self.assertNotIn("private-key-for-test", prompt + self.log.getvalue())
        self.assertNotIn("do not include", prompt)
        with self.assertRaises(ValueError):
            providers.ask(self.s.model, [])
        self.assertEqual(self.chat.call_count, 1)

    def test_admin_and_denial(self):
        self.s.command("/nodes")
        self.yes.return_value = False
        self.s.command("/nodes connect lab")
        self.s.command("/nodes remove lab")
        self.s.command("/nodes benchmark lab")
        self.get.assert_not_called()
        self.yes.return_value = True
        for sub in ("models lab", "status lab", "benchmark lab alpha", "connect lab"):
            self.s.command("/nodes " + sub)
        self.chat.assert_called_once()
        self.assertIn("verified reply", self.log.getvalue())
        self.s.command("/nodes remove lab")
        self.assertIsNone(self.s.model.node)
        self.assertEqual(nodes.providers_list(self.s.store.db), [])

    def test_registration_replaced(self):
        self.s.command("/nodes connect lab")
        db = self.s.store.db
        node_registry.remove(db, "lab")
        node_registry.register(db, node_registry.parse("lab https://changed.test/v1"))
        with self.assertRaisesRegex(ValueError, "changed"):
            self.s.run("hello")
        self.chat.assert_not_called()
