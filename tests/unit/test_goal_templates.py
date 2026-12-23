"""Reusable plans never grant permissions, run steps or carry project paths."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import goal_templates, goals
from continuum_code.agents.goals import Step
from continuum_code.core.app import Session


class Templates(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.folder / "state"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(
            patch(
                "continuum_code.models.providers.ask",
                side_effect=AssertionError("model"),
            )
        )
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.s = self.open("one")
        self.db = self.s.store.db

    def open(self, name):
        root = self.folder / name
        root.mkdir(exist_ok=True)
        s = Session(root)
        self.addCleanup(s.store.db.close)
        return s

    def answers(self, *values):
        return patch("continuum_code.core.app.view.ask", side_effect=values)

    def test_built_in_templates_create_drafts_only(self):
        self.s.command("/goal template")
        for name in goal_templates.BUILT_IN:
            self.s.command(f"/goal template show {name}")
            self.s.command(f"/goal template use {name} Limit the retries")
        rows = self.db.execute("SELECT state,calls_used FROM goals").fetchall()
        self.assertEqual({tuple(r) for r in rows}, {("draft", 0)})
        self.assertEqual(len(rows), len(goal_templates.BUILT_IN))
        text = goals.show(self.s.store, 1)
        self.assertIn("Limit the retries", text)
        self.assertNotIn("{objective}", text)
        self.assertEqual(self.db.execute("SELECT count(*) FROM tasks").fetchone()[0], 0)
        self.assertEqual(list(self.s.root.iterdir()), [])

    def test_built_in_steps_never_ask_the_model_to_edit_tests(self):
        for steps in goal_templates.BUILT_IN.values():
            for step in steps:
                self.assertNotRegex(step.text, r"^(?:Add|Write|Create|Fix) tests")

    def test_saved_template_crosses_projects_without_paths(self):
        number = goals.create(
            self.s.store,
            "Private objective",
            [
                Step("Plan Private objective", ("internal/plan.py",)),
                Step("Check it", (), (1,)),
            ],
        )
        self.s.command(f"/goal template save {number} my-flow")
        dump = str(tuple(self.db.execute("SELECT * FROM goal_templates").fetchone()))
        for private in ("Private objective", "internal/plan.py", str(self.s.root)):
            self.assertNotIn(private, dump)
        other = self.open("two")
        other.command("/goal template use my-flow New aim")
        text = goals.show(other.store, 2)
        self.assertIn("Plan New aim", text)
        self.assertIn("Depends on · 1", text)
        self.assertNotIn("Files", text)

    def test_decline_replace_and_delete(self):
        goals.create(self.s.store, "First", [Step("one")])
        goals.create(self.s.store, "Second", [Step("two")])
        self.yes.return_value = False
        self.s.command("/goal template save 1 flow")
        with self.assertRaisesRegex(ValueError, "not found"):
            self.s.command("/goal template show flow")
        self.yes.return_value = True
        self.s.command("/goal template save 1 flow")
        self.yes.return_value = False
        self.s.command("/goal template save 2 flow")
        self.s.command("/goal template delete flow")
        self.assertEqual(goal_templates.load(self.s.store, "flow")[0].text, "one")
        self.yes.return_value = True
        self.s.command("/goal template save 2 flow")
        self.assertEqual(goal_templates.load(self.s.store, "flow")[0].text, "two")
        self.s.command("/goal template delete flow")
        with self.assertRaisesRegex(ValueError, "not found"):
            self.s.command("/goal template use flow Aim")

    def test_invalid_names_objectives_and_stored_data(self):
        goals.create(self.s.store, "First", [Step("one")])
        for name in ("Upper", "../x", "a" * 33, "", "implement"):
            with self.assertRaises(ValueError):
                self.s.command(f"/goal template save 1 {name}")
        for command in (
            "use implement",
            "use implement " + "x" * 501,
            # The objective fits but the filled step would not.
            "use implement " + "x" * 490,
            "use implement sk-" + "fake" * 12,
            "delete implement",
            "wrong",
        ):
            with self.assertRaises(ValueError):
                self.s.command("/goal template " + command)
        for i, bad in enumerate(
            ("{", "[]", '[["a",[1]]]', '[["a",[9]]]', '[["\\u001b[2J",[]]]', '[["a"]]')
        ):
            with self.db:
                self.db.execute(
                    "INSERT INTO goal_templates VALUES(?,0,?)", (f"bad{i}", bad)
                )
            with self.assertRaisesRegex(ValueError, "Unreadable"):
                self.s.command(f"/goal template use bad{i} Aim")
            self.s.command(f"/goal template delete bad{i}")
        self.assertEqual(self.db.execute("SELECT count(*) FROM goals").fetchone()[0], 1)

    def test_edit_draft(self):
        self.s.command("/goal template use implement Limit retries")
        with self.answers(
            "", "conf.py", "", "New text", "-", "-", "Extra", "", "2", ""
        ):
            self.s.command("/goal edit 1")
        _, steps, _ = goals.inspect_steps(self.s.store, 1)
        self.assertEqual(steps[0].paths, ("conf.py",))
        self.assertIn("Limit retries", steps[0].text)
        self.assertEqual(steps[1], Step("New text"))
        self.assertEqual(steps[2], Step("Extra", (), (2,)))
        with (
            self.answers("", "../x", "", "", "", "", "", "", "", ""),
            self.assertRaises(ValueError),
        ):
            self.s.command("/goal edit 1")
        with (
            self.answers("", "", "3", "", "", "1", "", "", "", ""),
            self.assertRaisesRegex(ValueError, "cycle"),
        ):
            self.s.command("/goal edit 1")
        self.yes.return_value = False
        with self.answers("Lost", *[""] * 9):
            self.s.command("/goal edit 1")
        self.assertEqual(goals.inspect_steps(self.s.store, 1)[1], steps)
        goals.accept(self.s.store, 1)
        with self.assertRaisesRegex(ValueError, "Only drafts"):
            self.s.command("/goal edit 1")

    def test_edit_detects_a_concurrent_acceptance(self):
        self.s.command("/goal template use implement Limit retries")

        def accept(question):
            goals.accept(self.open("one").store, 1)
            return True

        self.yes.side_effect = accept
        with (
            self.answers("Changed", *[""] * 6),
            self.assertRaisesRegex(ValueError, "another terminal"),
        ):
            self.s.command("/goal edit 1")
        self.assertNotIn("Changed", goals.show(self.s.store, 1))


if __name__ == "__main__":
    unittest.main()
