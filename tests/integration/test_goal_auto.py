"""Automatic goal steps with real tests, storage and approvals, and a fake model."""

import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import goals
from continuum_code.core import app, task_resources
from continuum_code.execution import diagnostics
from continuum_code.models import providers


class Automatic(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "project"
        self.root.mkdir()
        (self.root / "test_config.py").write_text(
            "import unittest\nclass Check(unittest.TestCase):\n def test_limit(self):\n"
            "  from config import limit\n  self.assertGreater(limit,0)\n"
        )
        self.s = app.Session(self.root)
        self.s.model = providers.Model()
        self.addCleanup(self.s.store.db.close)
        self.db = self.s.store.db
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.values = iter(range(1, 50))
        self.last = None
        self.during = None
        self.model = self.enterContext(
            patch("continuum_code.models.providers.ask", side_effect=self.reply)
        )

    def edit(self, name, old, new):
        return {"reply": "Done", "edits": [{"file": name, "before": old, "after": new}]}

    def reply(self, *args, **kwargs):
        task_resources.reserve(1, 200)
        if self.during:
            self.during()
        old, self.last = self.last, f"limit={next(self.values)}"
        return self.edit("config.py", old or "", self.last)

    def plan(self, count=2, paths=("config.py",)):
        steps = [
            goals.Step(f"Set limit {i}", paths, (i - 1,) if i > 1 else ())
            for i in range(1, count + 1)
        ]
        number = goals.create(self.s.store, "Limits", steps)
        goals.accept(self.s.store, number)
        return number

    def count(self, table):
        return self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def untouched(self):
        self.assertEqual([p.name for p in self.root.iterdir()], ["test_config.py"])
        self.assertEqual(self.count("tasks"), 0)
        self.assertEqual(self.count("changes"), 0)

    def test_steps_run_in_memory_then_apply_with_one_review(self):
        self.plan(3)
        self.during = self.untouched
        self.s.command("/goal auto 1 5")
        self.assertEqual(self.yes.call_count, 2)
        self.assertEqual((self.root / "config.py").read_text(), "limit=3")
        text = goals.show(self.s.store, 1)
        self.assertEqual(text.count("[done]"), 3)
        self.assertIn("done", text.splitlines()[0])
        self.assertIsNone(task_resources.plan_charge.get())
        # Each step keeps its own journal entry and can be rolled back.
        self.s.command("/rollback 3")
        self.assertEqual((self.root / "config.py").read_text(), "limit=2")

    def test_review_shows_every_step_and_not_only_the_result(self):
        self.plan(3)
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.s.command("/goal auto 1 5")
        for value in ("limit=1", "limit=2", "limit=3"):
            self.assertIn(value, out.getvalue())

    def test_rules_are_reviewed_before_the_run_and_never_during_it(self):
        rules = self.root / "AGENTS.md"
        rules.write_text("Prefer short names.\n")
        self.plan()
        self.s.interactive = True
        self.yes.side_effect = [True, True, False]
        self.s.command("/goal auto 1")
        self.assertIn("rules from AGENTS.md", self.yes.call_args_list[0].args[0])
        for call in self.model.call_args_list:
            self.assertIn("Prefer short names", call.args[1][0]["content"])
        self.model.reset_mock()
        self.s.interactive = False
        rules.write_text("Prefer long names.\n")
        self.last = None
        self.yes.side_effect = [True, False]
        self.s.command("/goal auto 1")
        self.model.assert_called()
        self.assertNotIn("Prefer", str(self.model.call_args_list))

    def test_new_check_errors_are_corrected_in_memory(self):
        self.plan(1)
        seen = []

        def assess(session, before, files):
            seen.append(files["config.py"])
            bad = files["config.py"] == "limit=1"
            found = [diagnostics.Finding("ruff", "config.py", 1, 1, "E1", "bad")]
            return diagnostics.Outcome(("Ruff",), tuple(found) if bad else ())

        with (
            patch.object(diagnostics, "approved", return_value=[{"tool": "ruff"}]),
            patch.object(diagnostics, "current"),
            patch.object(diagnostics, "assess", side_effect=assess),
        ):
            self.s.command("/goal auto 1")
        self.assertEqual(seen, ["limit=1", "limit=2"])
        self.assertIn("config.py:1: E1 bad", str(self.model.call_args_list[1]))
        self.assertEqual((self.root / "config.py").read_text(), "limit=2")

    def test_decline_before_or_after(self):
        self.plan()
        self.yes.side_effect = [False]
        self.s.command("/goal auto 1")
        self.model.assert_not_called()
        self.yes.side_effect = [True, False]
        self.s.command("/goal auto 1")
        self.untouched()
        self.assertIn("calls 2/", goals.show(self.s.store, 1))
        self.assertFalse(self.s.pending())

    def test_last_call_of_the_budget_can_still_apply(self):
        self.plan()
        with self.db:
            self.db.execute("UPDATE goals SET call_limit=2")
        self.s.command("/goal auto 1")
        self.assertEqual(goals.show(self.s.store, 1).count("[done]"), 2)

    def test_exhausted_budget_keeps_verified_prefix(self):
        self.plan(3)
        with self.db:
            self.db.execute("UPDATE goals SET call_limit=1")
        self.s.command("/goal auto 1")
        self.assertEqual((self.root / "config.py").read_text(), "limit=1")
        self.assertRegex(goals.show(self.s.store, 1), "budget exhausted.*1/1")

    def test_outside_file_stops_without_writing(self):
        self.plan()
        self.model.side_effect = lambda *a, **k: self.edit("other.py", "", "x=1")
        self.s.command("/goal auto 1")
        self.untouched()
        self.assertEqual(self.yes.call_count, 1)

    def test_failing_tests_use_bounded_attempts(self):
        self.plan()
        self.s.preferences.layers["global"]["attempts"] = 2
        with patch(
            "continuum_code.execution.runner.test", return_value=(False, "failed")
        ):
            self.s.command("/goal auto 1")
        self.assertEqual(self.model.call_count, 2)
        self.untouched()

    def test_time_limit(self):
        self.plan()
        clock = time.monotonic
        late = [0]
        self.during = lambda: late.__setitem__(0, 61)
        with patch.object(
            task_resources.time, "monotonic", side_effect=lambda: clock() + late[0]
        ):
            self.s.command("/goal auto 1 1")
        self.assertEqual(self.model.call_count, 1)
        self.untouched()

    def test_interrupt_leaves_nothing(self):
        self.plan()
        self.model.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.s.command("/goal auto 1")
        self.untouched()
        self.assertIsNone(task_resources.plan_charge.get())
        self.assertIn("[ready]", goals.show(self.s.store, 1))

    def test_external_edit_during_run_or_review(self):
        self.plan()
        checks = self.root / "test_config.py"
        original = checks.read_text()
        self.during = lambda: checks.write_text(original + "# mine\n")
        with self.assertRaisesRegex(ValueError, "Project changed"):
            self.s.command("/goal auto 1")
        self.assertEqual(checks.read_text(), original + "# mine\n")
        self.assertFalse((self.root / "config.py").exists())
        self.during, self.last = None, None

        def approve(question):
            if question.startswith("Apply"):
                (self.root / "config.py").write_text("mine")
            return True

        self.yes.side_effect = approve
        with self.assertRaisesRegex(ValueError, "Project changed"):
            self.s.command("/goal auto 1")
        self.assertEqual((self.root / "config.py").read_text(), "mine")
        self.assertEqual(self.count("changes"), 0)

    def test_cancelled_elsewhere_stops_before_the_next_call(self):
        self.plan()
        self.during = lambda: goals.cancel(self.s.store, 1)
        with self.assertRaisesRegex(ValueError, "no longer active"):
            self.s.command("/goal auto 1")
        # The second request is refused before reaching the provider.
        self.assertEqual(
            self.db.execute("SELECT calls_used FROM goals").fetchone()[0], 1
        )
        self.assertEqual(self.yes.call_count, 1)
        self.untouched()

    def test_refuses_unscoped_steps_missing_tests_and_bad_input(self):
        self.plan(paths=())
        with self.assertRaisesRegex(ValueError, "explicit files"):
            self.s.command("/goal auto 1")
        goals.cancel(self.s.store, 1)
        self.plan()
        for bad in ("", "x", "2 0", "2 31", "2 5 5"):
            with self.assertRaises(ValueError):
                self.s.command("/goal auto " + bad)
        self.model.assert_not_called()
        self.s.mode = "plan"
        with self.assertRaises(ValueError):
            self.s.command("/goal auto 2")
        self.s.mode = "isolated"
        (self.root / "test_config.py").unlink()
        self.s.command("/goal auto 2")
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
