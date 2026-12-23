"""Real task, store, runner and approval flow with deterministic inference."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import goals
from continuum_code.core import app, task_resources, tasks
from continuum_code.models import providers


class Execution(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "project"
        self.root.mkdir()
        (self.root / "test_config.py").write_text(
            "import unittest\nclass Check(unittest.TestCase):\n def test_limit(self):\n  from config import limit\n  self.assertGreater(limit,0)\n"
        )
        self.s = self.session()
        self.store = self.s.store
        self.db = self.store.db
        self.enterContext(patch("continuum_code.core.app.yes", return_value=True))
        self.model = self.enterContext(
            patch("continuum_code.models.providers.ask", side_effect=self.reply)
        )
        self.target = "config.py"

    def session(self):
        s = app.Session(self.root)
        s.model = providers.Model()
        self.addCleanup(s.store.db.close)
        return s

    def reply(self, *args, **kwargs):
        task_resources.reserve(1, 200)
        old = (self.root / "config.py").exists()
        return {
            "reply": "Configuration",
            "edits": [
                {
                    "file": self.target,
                    "before": "limit=1" if old else "",
                    "after": "limit=2" if old else "limit=1",
                }
            ],
        }

    def plan(self):
        n = goals.create(
            self.store,
            "Limits",
            [
                goals.Step("Add setting", ("config.py",)),
                goals.Step("Raise setting", ("config.py",), (1,)),
            ],
        )
        goals.accept(self.store, n)

    def test_two_steps_and_restart(self):
        self.plan()
        self.s.mode = "direct"
        self.s.command("/goal next 1")
        self.assertEqual(self.s.mode, "isolated")
        self.assertIn("[ready] Raise", goals.show(self.store, 1))
        self.assertEqual((self.root / "config.py").read_text(), "limit=1")
        self.session().command("/goal next 1")
        self.assertEqual((self.root / "config.py").read_text(), "limit=2")
        self.assertEqual(goals.show(self.store, 1).count("[done]"), 2)
        self.assertEqual(
            tuple(self.db.execute("SELECT state,calls_used FROM goals").fetchone()),
            ("done", 2),
        )
        with self.assertRaises(ValueError):
            self.s.command("/goal next 1")
        self.assertEqual(self.model.call_count, 2)
        (self.root / "config.py").write_text("limit=3")
        self.assertIn("stale", goals.show(self.store, 1))

    def test_stale_proposal_or_cancel_cannot_advance(self):
        self.plan()
        with patch("continuum_code.core.app.yes", side_effect=[True, False]):
            self.s.command("/goal next 1")
        self.assertTrue(self.s.pending())
        other = self.session()
        with self.assertRaises(ValueError):
            other.command("/goal next 1")
        goals.cancel(other.store, 1)
        with self.assertRaisesRegex(ValueError, "no longer active"):
            self.s.command("/apply")
        self.assertFalse((self.root / "config.py").exists())
        self.assertEqual(self.model.call_count, 1)

    def test_step_scope_and_retry_meter(self):
        self.plan()
        self.target = "wrong.py"
        with self.assertRaisesRegex(ValueError, "planned files"):
            self.s.command("/goal next 1")
        self.assertFalse(self.s.pending())
        self.assertFalse((self.root / self.target).exists())
        self.assertEqual(tasks.find(self.store, 1)["state"], "paused")
        with self.db:
            self.db.execute("UPDATE goals SET call_limit=1")
        with (
            goals.metered(self.store, 1),
            self.assertRaisesRegex(ValueError, "exhausted"),
        ):
            task_resources.reserve(1, 20)
        self.assertIsNone(task_resources.plan_charge.get())

    def test_interrupt_continue_without_replay(self):
        self.plan()
        self.model.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.s.command("/goal next 1")
        self.model.side_effect = self.reply
        self.session().command("/continue 1")
        self.assertEqual(self.db.execute("SELECT count(*) FROM tasks").fetchone()[0], 1)
        self.assertIn("[done] Add", goals.show(self.store, 1))

    def test_failed_checks_never_unlock_dependency(self):
        self.s.preferences.layers["global"]["attempts"] = 1
        self.plan()
        with patch("continuum_code.core.app.test", return_value=(False, "fail")):
            self.s.command("/goal next 1")
        if self.s.pending():
            self.s.command("/apply")
        self.assertIn("[needs check]", goals.show(self.store, 1))
        with self.assertRaises(ValueError):
            self.s.command("/goal next 1")
        self.s.command("/goal verify 1")
        self.assertIn("[ready] Raise", goals.show(self.store, 1))

    def apply_unchecked(self):
        """Apply step 2 of a dependent plan after its tests fail."""
        self.s.preferences.layers["global"]["attempts"] = 1
        self.plan()
        self.s.command("/goal next 1")
        self.assertIn("[done] Add", goals.show(self.store, 1))
        with patch("continuum_code.core.app.test", return_value=(False, "fail")):
            self.s.command("/goal next 1")
        if self.s.pending():
            self.s.command("/apply")

    def test_unchecked_dependent_step_can_be_verified(self):
        self.apply_unchecked()
        self.assertEqual(goals.show(self.store, 1).count("[needs check]"), 2)
        with self.assertRaisesRegex(ValueError, "/goal verify 1"):
            self.s.command("/goal next 1")
        with patch("continuum_code.core.app.test", return_value=(False, "fail")):
            self.s.command("/goal verify 1")
        self.assertEqual(goals.show(self.store, 1).count("[needs check]"), 2)
        self.session().command("/goal verify 1")
        self.assertEqual(goals.show(self.store, 1).count("[done]"), 2)
        self.assertEqual(
            self.db.execute("SELECT state FROM goals").fetchone()[0], "done"
        )
        self.assertEqual(self.model.call_count, 2)

    def test_unrelated_edit_to_unchecked_step_stays_stale(self):
        self.apply_unchecked()
        (self.root / "config.py").write_text("limit=9")
        self.assertIn("[stale] Raise", goals.show(self.store, 1))
        with self.assertRaisesRegex(ValueError, "Step 1 is stale"):
            self.s.command("/goal verify 1")

    def discard_first(self):
        with patch("continuum_code.core.app.yes", side_effect=[True, False]):
            self.s.command("/goal next 1")
        self.s.command("/discard")

    def test_discarded_step_can_retry(self):
        self.plan()
        self.discard_first()
        hint = "Step 1 is cancelled.*/goal retry 1 1.*/goal cancel 1.*/goal new"
        self.assertRegex(goals.show(self.store, 1), hint)
        for command in ("/goal next 1", "/goal verify 1"):
            with self.assertRaisesRegex(ValueError, hint):
                self.s.command(command)
        with self.assertRaisesRegex(ValueError, "already ended.*/goal show 1"):
            self.s.command("/continue 1")
        with patch("continuum_code.core.app.yes", return_value=False):
            self.s.command("/goal retry 1 1")
        self.assertIn("[cancelled]", goals.show(self.store, 1))
        self.s.command("/goal retry 1 1")
        self.assertIn("[ready] Add", goals.show(self.store, 1))
        self.s.command("/goal next 1")
        self.s.command("/goal next 1")
        self.assertEqual(goals.show(self.store, 1).count("[done]"), 2)
        # Every attempt stays charged and listed.
        self.assertEqual(
            self.db.execute("SELECT calls_used FROM goals").fetchone()[0], 3
        )
        self.assertEqual(tasks.find(self.store, 1)["state"], "cancelled")

    def test_retry_refuses_leftover_work(self):
        self.plan()
        with self.assertRaisesRegex(ValueError, "Only a discarded"):
            self.s.command("/goal retry 1 1")
        with patch("continuum_code.core.app.yes", side_effect=[True, False]):
            self.s.command("/goal next 1")
        self.session().command("/cancel 1")
        other = self.session()
        with self.assertRaisesRegex(ValueError, "still saved.*/resume 1"):
            other.command("/goal retry 1 1")
        with self.assertRaisesRegex(ValueError, "pending edits"):
            self.s.command("/goal retry 1 1")
        self.s.command("/discard")
        self.s.command("/goal retry 1 1")
        self.s.command("/goal next 1")
        with self.db:
            self.db.execute("UPDATE tasks SET state='cancelled' WHERE id=2")
        with self.assertRaisesRegex(ValueError, "/rollback 2"):
            self.s.command("/goal retry 1 1")
        self.s.command("/rollback 2")
        self.assertFalse((self.root / "config.py").exists())
        self.s.command("/goal retry 1 1")
        self.assertIn("[ready] Add", goals.show(self.store, 1))

    def test_active_budget_changes_only_with_consent(self):
        self.plan()
        with self.db:
            self.db.execute("UPDATE goals SET call_limit=1")
        self.s.command("/goal next 1")
        hint = "budget exhausted.*1/1.*/goal budget 1 .*/goal cancel 1"
        self.assertRegex(goals.show(self.store, 1), hint)
        with self.assertRaisesRegex(ValueError, hint):
            self.s.command("/goal next 1")
        with patch("continuum_code.core.app.yes", return_value=False):
            self.s.command("/goal budget 1 5")
        self.assertIn("1/1", goals.show(self.store, 1))
        for bad in ("49", "0", "x"):
            with self.assertRaises(ValueError):
                self.s.command("/goal budget 1 " + bad)
        self.s.command("/goal budget 1 2")
        self.s.command("/goal next 1")
        self.assertEqual(goals.show(self.store, 1).count("[done]"), 2)
        with self.assertRaisesRegex(ValueError, "already ended"):
            self.s.command("/goal budget 1 9")

    def test_budget_cannot_drop_below_calls_used(self):
        self.plan()
        self.s.command("/goal next 1")
        with self.db:
            self.db.execute("UPDATE goals SET calls_used=4")
        with self.assertRaisesRegex(ValueError, "already used"):
            self.s.command("/goal budget 1 3")

    def test_goal_chat_is_named_found_and_shown(self):
        from continuum_code.memory import project_memory
        from continuum_code.terminal.transcript import Transcript

        self.plan()
        self.s.command("/goal next 1")
        (row,) = self.store.chat_rows()
        self.assertTrue(row.label.startswith("Add setting"), row.label)
        self.assertEqual(len(self.store.chat_rows("add setting")), 1)
        view = Transcript()
        view.bind(self.s.history)
        self.assertIn("› Add setting", [line for line, _ in view.records])
        self.assertEqual(project_memory.records(self.store), [])

    def test_atomic_link_lost_race(self):
        self.plan()
        with self.db:
            self.db.execute("UPDATE goals SET state='cancelled'")
        with (
            self.assertRaises(ValueError),
            tasks.execute(self.s, "a", False, goal_step=(1, 1)),
        ):
            self.fail()
        self.assertFalse(self.db.execute("SELECT 1 FROM tasks").fetchone())

    def test_model_plan_untrusted_and_draft_only(self):
        self.model.side_effect = None
        self.model.return_value = {
            "steps": [{"text": "Do it", "paths": ["../x"], "deps": []}]
        }
        with self.assertRaises(ValueError):
            self.s.command("/goal draft Limit")
        self.assertIsNone(self.db.execute("SELECT id FROM goals").fetchone())
        self.model.return_value = {
            "steps": [{"text": "Do it", "paths": ["x.py"], "deps": []}]
        }
        self.s.command("/goal draft Limit")
        self.s.command("/goal budget 1 3")
        self.assertIn("draft", goals.show(self.store, 1))
        self.assertIn("0/3", goals.show(self.store, 1))
        self.assertIsNone(self.db.execute("SELECT id FROM tasks").fetchone())
        self.assertFalse((self.root / "x.py").exists())

    def test_draft_conflict_warns_without_learning_or_spending(self):
        self.s.command("/memory remember database = SQLite")
        goals.create(self.store, "Storage", [goals.Step("Usaremos PostgreSQL")])
        self.assertIn("Decision conflict", goals.show(self.store, 1))
        self.s.command("/goal accept 1")
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.s.command("/goal next 1")
        self.model.assert_not_called()
        self.assertIn("calls 0/", goals.show(self.store, 1))
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM project_decisions").fetchone()[0], 1
        )

    def test_current_decisions_invalidate_only_pending_steps(self):
        self.s.command("/memory remember database = SQLite")
        goals.create(
            self.store,
            "Storage",
            [
                goals.Step("Add database setting"),
                goals.Step("Change database setting", (), (1,)),
            ],
        )
        goals.accept(self.store, 1)
        self.s.command("/goal next 1")
        other = self.session()
        other.command("/memory remember theme = dark")
        self.assertIn("[ready]", goals.show(self.store, 1))
        other.command("/memory retract 1")
        view = goals.show(self.store, 1)
        self.assertIn("[done] Add", view)
        self.assertIn("[stale] Change", view)
        with self.assertRaises(ValueError):
            self.s.command("/goal next 1")
        self.assertEqual(self.model.call_count, 1)

    def test_evidence_requires_confirmation_and_disappears_on_rollback(self):
        self.s.command("/memory remember database = SQLite")
        goals.create(self.store, "Storage", [goals.Step("Add database setting")])
        goals.accept(self.store, 1)
        with self.assertRaises(ValueError):
            self.s.command("/goal link 1 1 1")
        self.s.command("/goal next 1")
        self.assertIn("/goal link 1 1 1", goals.show(self.store, 1))
        with patch("continuum_code.core.app.yes", return_value=False):
            self.s.command("/goal link 1 1 1")
        self.assertNotIn("Verified evidence", goals.show(self.store, 1))
        with self.assertRaises(ValueError):
            self.s.command("/goal link 1 1 99")
        self.s.command("/goal link 1 1 1")
        self.assertIn("Verified evidence", goals.show(self.store, 1))
        self.s.command("/memory off")
        self.assertNotIn("Verified evidence", goals.show(self.store, 1))
        self.s.command("/memory on")
        self.s.command("/rollback 1")
        self.assertIsNone(
            self.db.execute("SELECT evidence FROM goal_context").fetchone()[0]
        )
        self.assertNotIn("Verified evidence", goals.show(self.store, 1))

    def test_recheck_memory_before_applying_proposal(self):
        goals.create(self.store, "Storage", [goals.Step("Add database setting")])
        goals.accept(self.store, 1)
        with patch("continuum_code.core.app.yes", side_effect=[True, False]):
            self.s.command("/goal next 1")
        self.session().command("/memory remember database = SQLite")
        with self.assertRaisesRegex(ValueError, "decisions changed"):
            self.s.command("/apply")
        self.assertFalse((self.root / "config.py").exists())

    def test_model_step_is_not_a_user_decision_even_after_execution(self):
        from continuum_code.memory import project_memory

        self.model.side_effect = None
        self.model.return_value = {
            "steps": [{"text": "Usaremos PostgreSQL", "paths": [], "deps": []}]
        }
        self.s.command("/goal draft Storage")
        self.s.command("/goal accept 1")
        self.assertEqual(project_memory.records(self.store), [])
        self.model.side_effect = self.reply
        self.s.command("/goal next 1")
        self.assertIn("[done]", goals.show(self.store, 1))
        self.assertEqual(project_memory.records(self.session().store), [])
