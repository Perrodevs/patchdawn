import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.models.providers import Model


class NamedReviewers(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        project = root / "project"
        project.mkdir()
        (project / "item.py").write_text("a = 2")
        self.s = Session(project)
        self.addCleanup(self.s.store.db.close)
        self.answer = self.enterContext(patch("builtins.input", return_value="y"))
        self.cmd = self.s.command
        self.new = "/agents new helper tests disk studio small"

    def test_refuse_create_and_escalation(self):
        self.answer.return_value = ""
        self.cmd(self.new)
        with self.assertRaises(ValueError):
            self.cmd("/agents use helper disk item.py")
        self.answer.return_value = "y"
        self.cmd(self.new)
        self.answer.return_value = ""
        self.cmd("/agents edit helper review both ollama large")
        self.cmd("/agents delete helper")
        with self.assertRaisesRegex(ValueError, "source"):
            self.cmd("/agents use helper pending item.py")
        with patch("continuum_code.agents.subagents.read") as read:
            self.cmd("/agents use helper disk item.py")
            read.assert_not_called()

    def test_use_edit_and_remove(self):
        original = self.s.model
        self.cmd(self.new)
        self.cmd("/agents edit helper tests both ollama medium")
        self.cmd("/agents list")
        with patch("continuum_code.agents.subagents.models", return_value=["medium"]), patch(
            "continuum_code.agents.subagents.ask", return_value={"reply": "example"}
        ) as ask:
            self.cmd("/agents use helper disk item.py")
            self.assertEqual(ask.call_args.args[0], Model("Ollama", "medium"))
            self.assertTrue(ask.call_args.kwargs["review_only"])
        self.assertEqual(self.s.model, original)
        self.cmd("/agents delete helper")
        with self.assertRaises(ValueError):
            self.cmd("/agents use helper disk item.py")

    def test_reject_unknown_access_and_cloud(self):
        for spec in ("tests write studio model", "tests disk ollama remote:cloud",
                     "tests both other model", "shell disk studio model"):
            with self.assertRaises(ValueError):
                self.cmd("/agents new helper " + spec)
        self.answer.assert_not_called()
