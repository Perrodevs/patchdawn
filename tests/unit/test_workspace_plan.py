"""End-to-end workspace coordination with the real private SQLite store."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from continuum_code.core.app import Session
from continuum_code.memory import storage
from continuum_code.workspace.multi_workspace import workspace_command


class PlanTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "private")))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.ui = base / "ui"
        self.server = base / "server"
        self.ui.mkdir()
        self.server.mkdir()
        self.a = self.ui / "a.py"
        self.a.write_text("a=1")
        self.b = self.server / "b.py"
        self.s = self.chat(self.ui)
        self.s.files["a.py"] = "a=2"
        self.s.log("assistant", "local A")
        self.s.save()
        other = self.chat(self.server)
        other.files["b.py"] = "b=2"
        other.log("assistant", "local B")
        other.save()
        self.cmd(f"add backend {self.server}")
        self.cmd("access home edit")
        self.cmd("access backend edit")
        self.cmd("depends home backend")
        self.plan = f"plan home:{self.s.store.id} backend:{other.store.id}"
        self.cmd(self.plan)

    def chat(self, root):
        session = Session(root)
        self.addCleanup(session.store.db.close)
        return session

    def cmd(self, arg, yes=lambda _: True):
        workspace_command(self.s, arg, yes)

    def test_preview_separate_consents_and_rollback(self):
        self.cmd("plan")
        self.cmd("diff 1")
        self.assertIn("+b=2", self.output.getvalue())
        self.assertNotIn("local B", str(self.s.history))
        consent = Mock(side_effect=[True, False])
        self.cmd("apply 1", consent)
        self.assertIn("backend", consent.call_args_list[0].args[0])
        self.assertFalse(self.b.exists())
        self.assertEqual(self.a.read_text(), "a=1")
        self.cmd("apply 1")
        self.assertEqual(self.a.read_text(), "a=2")
        self.assertEqual(self.b.read_text(), "b=2")
        self.assertFalse(self.s.pending())
        self.assertNotIn("local B", str(self.s.history))
        self.cmd("rollback 1")
        self.assertEqual(self.a.read_text(), "a=1")
        self.assertFalse(self.b.exists())
        self.assertFalse(self.s.pending())
        self.cmd("rollback 1", Mock(side_effect=AssertionError))

    def test_changed_during_approval_stops_all_writes(self):
        def confirm(_):
            self.a.write_text("manual")
            return True

        with self.assertRaises(ValueError):
            self.cmd("apply 1", confirm)
        self.assertFalse(self.b.exists())
        self.assertEqual(self.a.read_text(), "manual")

    def test_permission_change_invalidates_approval(self):
        def confirm(_):
            self.cmd("access backend read")
            return True

        with self.assertRaises(ValueError):
            self.cmd("apply 1", confirm)
        self.assertFalse(self.b.exists())
        self.assertEqual(self.a.read_text(), "a=1")

    def test_plan_mode_blocks_writes(self):
        self.s.mode = "plan"
        with self.assertRaises(ValueError):
            self.cmd("apply 1", Mock(side_effect=AssertionError))
        self.assertFalse(self.b.exists())

    def test_conflict_during_rollback_preserves_both(self):
        self.cmd("apply 1")
        self.b.write_text("external")
        with self.assertRaises(ValueError):
            self.cmd("rollback 1")
        self.assertEqual(self.a.read_text(), "a=2")
        self.assertEqual(self.b.read_text(), "external")

    def test_recovery_after_replace_never_replays(self):
        replace = storage.write

        def interrupted(*args, **options):
            replace(*args, **options)
            raise KeyboardInterrupt

        with (
            patch("continuum_code.memory.storage.write", side_effect=interrupted),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.cmd("apply 1")
        self.assertTrue(self.b.exists())
        self.assertEqual(self.a.read_text(), "a=1")
        self.s = self.chat(self.ui)
        with patch("continuum_code.memory.storage.write", wraps=replace) as write:
            self.cmd("recover 1")
            write.assert_called_once()
            self.cmd("recover 1", Mock(side_effect=AssertionError))
        self.assertEqual(self.a.read_text(), "a=2")
        self.cmd("rollback 1")
        self.assertFalse(self.b.exists())
        self.assertEqual(self.a.read_text(), "a=1")

    def test_other_project_does_not_see_plan(self):
        self.s = self.chat(self.server)
        with self.assertRaises(ValueError):
            self.cmd("diff 1")

    def test_changed_chat_revision_denied(self):
        self.s.log("assistant", "updated")
        self.s.save()
        with self.assertRaisesRegex(ValueError, "stale"):
            self.cmd("apply 1")
        self.assertFalse(self.b.exists())

    def test_other_pending_anchor_chat_blocks_writes(self):
        self.s = self.chat(self.ui)
        self.s.files["a.py"] = "manual=4"
        self.s.log("assistant", "hold this")
        self.s.save()
        with self.assertRaisesRegex(ValueError, "pause"):
            self.cmd("apply 1")
        self.assertFalse(self.b.exists())
        self.assertEqual(self.s.pending()["a.py"][1], "manual=4")

    def test_rollback_partial_plan_preserves_original_pending_task(self):
        self.s.history.append(
            {
                "role": "assistant",
                "content": "Proposal",
                "implementation": ["provider", "model"],
            }
        )
        self.s.save(step="proposal")
        self.cmd(self.plan)
        original = storage.write

        def fail_second(root, *args, **options):
            if root == self.ui:
                raise OSError("full")
            original(root, *args, **options)

        with (
            patch("continuum_code.memory.storage.write", side_effect=fail_second),
            self.assertRaises(OSError),
        ):
            self.cmd("apply 2")
        self.assertTrue(self.b.exists())
        self.cmd("rollback 2")
        self.assertFalse(self.b.exists())
        self.assertTrue(self.s.pending())
        self.assertEqual(
            self.s.store.db.execute(
                "select state from tasks where chat=?", (self.s.store.id,)
            ).fetchone()[0],
            "pending",
        )
