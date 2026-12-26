import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.agents.away import watch_row


class DiffRoutines(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        project = root / "app"
        project.mkdir()
        (project / "a.py").write_text("a=1")
        self.s = Session(project)
        self.addCleanup(self.s.store.db.close)
        self.cmd = self.s.command
        self.yes = self.enterContext(patch("continuum_code.core.app.yes", return_value=True))
        self.cmd("/agents new helper tests pending studio small")
        self.s.files["a.py"] = "a=2"
        self.s.save()
        self.enterContext(patch("continuum_code.agents.subagents.models", return_value=["small"]))
        self.ask = self.enterContext(patch("continuum_code.agents.subagents.ask",
                                           return_value={"reply": "Use a test"}))

    def test_trigger_and_exhaustion(self):
        self.cmd("/away watch helper 1")
        self.cmd("/away")
        self.cmd("/diff")
        self.ask.assert_not_called()
        self.yes.return_value = False
        self.cmd("/diff a.py")
        self.ask.assert_not_called()
        self.assertEqual(watch_row(self.s.store)["remaining"], 1)
        self.yes.return_value = True
        self.cmd("/diff a.py")
        self.cmd("/diff a.py")
        self.ask.assert_called_once()
        self.assertIsNone(watch_row(self.s.store))
        self.assertEqual((self.s.root / "a.py").read_text(), "a=1")

    def test_cancel_during_consent(self):
        self.cmd("/away watch helper 2")
        def cancel(question):
            from continuum_code.agents.away import watch
            watch(self.s, "cancel", "", self.yes)
            return True
        self.yes.side_effect = cancel
        self.cmd("/diff a.py")
        self.ask.assert_not_called()
        self.assertIsNone(watch_row(self.s.store))

    def test_limits_and_decline(self):
        for arg in ("helper 0", "helper 11", "missing 2"):
            with self.assertRaises(ValueError):
                self.cmd("/away watch " + arg)
        self.yes.return_value = False
        self.cmd("/away watch helper 1")
        self.assertIsNone(watch_row(self.s.store))

    def test_replacing_agent_drops_watch(self):
        self.cmd("/away watch helper 4")
        self.cmd("/agents edit helper tests both studio small")
        self.assertIsNone(watch_row(self.s.store))
        self.cmd("/diff a.py")
        self.ask.assert_not_called()

    def test_agent_changed_during_setup(self):
        def edit(question):
            self.s.store.db.execute("UPDATE local_reviewers SET role='review'")
            return True
        self.yes.side_effect = edit
        with self.assertRaisesRegex(ValueError, "Agent changed"):
            self.cmd("/away watch helper 4")
        self.assertIsNone(watch_row(self.s.store))
