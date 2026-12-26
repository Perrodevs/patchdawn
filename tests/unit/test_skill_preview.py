import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.integrations.procedures import find, names


class SkillPreview(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        project = root / "app"
        project.mkdir()
        self.s = Session(project)
        self.addCleanup(self.s.store.db.close)
        self.db = self.s.store.db

    def test_full_preview_then_approval(self):
        prompt = "Describe " + "the example " * 95 + "in Spanish."
        with patch("continuum_code.terminal.console_view.details") as preview:
            def answer(question):
                if "Install" in question:
                    lines = preview.call_args.args[0]
                    self.assertEqual(lines[-1], prompt)
                    self.assertIn("/skill tutor", lines[1])
                    self.assertNotIn("tutor", names(self.db))
                    return "y"
                return prompt if "Instruction" in question else ""
            with patch("builtins.input", side_effect=answer):
                self.s.command("/skill add tutor")
            self.assertEqual(find(self.db, "tutor").prompt, prompt)
            self.assertFalse(find(self.db, "tutor").edit)

    def test_edit_consent_is_not_install_consent(self):
        with patch("builtins.input", side_effect=["Review code", "y", ""]):
            self.s.command("/skill add tutor")
        self.assertNotIn("tutor", names(self.db))

    def test_invisible(self):
        with patch("builtins.input", side_effect=["Review\u3164code", "y"]):
            with self.assertRaises(ValueError):
                self.s.command("/skill add tutor")
        self.assertNotIn("tutor", names(self.db))
