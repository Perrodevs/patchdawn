"""Saved plans in disposable projects. No provider or network needed."""

import io
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import goals
from continuum_code.agents.goals import Step
from continuum_code.agents.team import fingerprint
from continuum_code.core.app import Session


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.folder / "state"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(
            patch("socket.socket.connect", side_effect=AssertionError("network"))
        )
        self.enterContext(
            patch(
                "continuum_code.core.app.propose", side_effect=AssertionError("model")
            )
        )
        self.root = self.folder / "project"
        self.root.mkdir()
        self.session = self.open(self.root)
        self.store = self.session.store
        self.db = self.store.db

    def open(self, root):
        s = Session(root)
        self.addCleanup(s.store.db.close)
        return s

    def count(self, table):
        return self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def test_decline_keeps_draft_without_execution(self):
        answers = [
            "Show the limit",
            "report.py",
            "2",
            "Raise limit",
            "conf.py",
            "",
            "",
            "n",
        ]
        with patch("builtins.input", side_effect=answers):
            self.session.command("/goal new Raise and report")
        self.assertEqual(self.count("goal_steps"), 2)
        other = self.open(self.root)
        other.command("/goal show 1")
        text = self.out.getvalue()
        for value in (
            "draft",
            "1. [blocked] Show the limit",
            "2. [ready] Raise limit",
            "report.py",
            "Depends on · 2",
        ):
            self.assertIn(value, text)
        with patch("builtins.input", return_value="y"):
            other.command("/goal accept 1")
        self.assertIn("active", goals.show(self.store, 1))
        self.assertEqual(other.mode, "isolated")
        self.assertEqual(list(self.root.iterdir()), [])
        for table in ("chats", "changes", "tasks", "usage_log"):
            self.assertEqual(self.count(table), 0)
        self.assertEqual(
            self.db.execute("SELECT calls_used FROM goals").fetchone()[0], 0
        )
        with patch("builtins.input", return_value="n"):
            other.command("/goal next 1")
        self.assertEqual(self.count("tasks"), 0)

    def test_cycle_and_self_loop_leave_nothing(self):
        for steps in (
            [Step("a", deps=(1,))],
            [Step("a", deps=(2,)), Step("b", deps=(1,))],
        ):
            with self.assertRaisesRegex(ValueError, "cycle"):
                goals.create(self.store, "bad", steps)
        self.assertEqual(self.count("goals"), 0)
        self.assertEqual(self.count("goal_steps"), 0)

    def test_dependency_must_be_local(self):
        goals.create(self.store, "other", [Step("a"), Step("b")])
        for dep in (2, 99, 0, -1, True, "1"):
            with self.assertRaisesRegex(ValueError, "this plan"):
                goals.create(self.store, "bad", [Step("a", deps=(dep,))])
        self.assertEqual(self.count("goals"), 1)

    def test_project_isolation(self):
        goals.create(self.store, "private title", [Step("private step")])
        root = self.folder / "other"
        root.mkdir()
        other = self.open(root)
        other.command("/goal")
        for action in ("show", "accept", "cancel"):
            with self.assertRaisesRegex(ValueError, "Goal not found in this project"):
                other.command(f"/goal {action} 1")
        self.assertNotIn("private", self.out.getvalue())
        self.assertIn("draft", goals.show(self.store, 1))

    def test_secret_rejected_before_storage(self):
        secret = "sk-" + "fake" * 12
        with self.assertRaisesRegex(ValueError, "credentials"):
            self.session.command("/goal new " + secret)
        with self.assertRaisesRegex(ValueError, "credentials"):
            goals.create(self.store, "title", [Step("first"), Step(secret)])
        with self.assertRaises(ValueError):
            goals.create(self.store, "title", [Step("first", (secret + ".py",))])
        self.assertEqual(self.count("goals"), 0)
        self.assertEqual(self.count("goal_steps"), 0)
        self.assertNotIn(secret, "\n".join(self.db.iterdump()))
        self.assertNotIn(secret, self.out.getvalue())

    def test_paths_and_limits(self):
        (self.root / ".continuumignore").write_text("ignored.py\n")
        (self.root / "link").symlink_to(self.folder)
        for path in (
            "../oops.py",
            "/tmp/a.py",
            "tests/a.py",
            "AGENTS.md",
            "ignored.py",
            "link/a.py",
            ".env",
        ):
            with self.assertRaisesRegex(ValueError, "path"):
                goals.create(self.store, "title", [Step("change", (path,))])
        for steps in (
            [],
            [Step("a")] * 9,
            [Step("a" * 501)],
            [Step(" ")],
            [Step("bad\ntext")],
        ):
            with self.assertRaises(ValueError):
                goals.create(self.store, "title", steps)
        self.assertEqual(self.count("goals"), 0)

    def test_atomic_on_error_in_second_step(self):
        self.db.execute("""CREATE TEMP TRIGGER stop BEFORE INSERT ON goal_steps
                        WHEN NEW.position=2 BEGIN SELECT RAISE(ABORT,'stop'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            goals.create(self.store, "title", [Step("a"), Step("b")])
        self.assertEqual(self.count("goals"), 0)
        self.assertEqual(self.count("goal_steps"), 0)

    def test_accept_and_cancel_across_sessions(self):
        other = self.open(self.root)
        one, two = [
            goals.create(self.store, name, [Step("first")]) for name in ("one", "two")
        ]
        goals.accept(self.store, one)
        with self.assertRaisesRegex(ValueError, "active"):
            goals.accept(other.store, two)
        with patch("builtins.input", return_value="n"):
            other.command("/goal cancel 1")
        self.assertIn("active", goals.show(self.store, one))
        with patch("builtins.input", return_value="y"):
            other.command("/goal cancel 1")
        self.assertIn("[cancelled]", goals.show(self.store, one))
        with self.assertRaises(ValueError):
            goals.accept(self.store, one)
        goals.accept(other.store, two)
        self.assertIn("active", goals.show(self.store, two))

    def test_existing_database_keeps_chats(self):
        with self.db:
            self.db.execute("DROP TABLE goal_steps")
            self.db.execute("DROP TABLE goals")
            self.db.execute(
                "INSERT INTO chats(project,history,pending) VALUES(?, '[]','{}')",
                (self.store.key,),
            )
        before = tuple(self.db.execute("SELECT * FROM chats").fetchone())
        goals.create(self.open(self.root).store, "title", [Step("first")])
        self.assertEqual(
            tuple(self.db.execute("SELECT * FROM chats").fetchone()), before
        )

    def test_derived_state_from_recorded_rows(self):
        # Fixture only. The planning command never launches or links a task.
        number = goals.create(self.store, "title", [Step("a"), Step("b", deps=(1,))])
        goals.accept(self.store, number)
        (self.root / "a.py").write_text("x=2")
        with self.db:
            self.db.execute(
                """INSERT INTO tasks(project,revision,prompt,readonly,state,step)
                VALUES(?,0,'a',0,'completed','applied')""",
                (self.store.key,),
            )
            self.db.execute(
                "INSERT INTO changes(project,name,new,state) VALUES(?,'a.py','x=2','applied')",
                (self.store.key,),
            )
            self.db.execute("INSERT INTO batches VALUES(1,'task:1')")
            self.db.execute(
                "UPDATE goal_steps SET task=1,checked=? WHERE position=1",
                (fingerprint({"a.py": "x=2"}),),
            )
        self.assertIn("[done]", goals.show(self.store, number))
        (self.root / "a.py").write_text("external")
        result = goals.show(self.store, number)
        self.assertIn("[stale]", result)
        self.assertIn("[blocked]", result)
        self.assertEqual((self.root / "a.py").read_text(), "external")

    def test_state_table(self):
        applied = {"state": "completed", "step": "applied"}
        changes = [{"state": "applied", "name": "a.py", "new": "new"}]
        verified = {"files": {"a.py": "new"}, "checked": "same", "current": "same"}
        for expected, deps, task, rows, evidence in [
            ("ready", ["done"], None, [], {}),
            ("blocked", ["paused"], None, [], {}),
            ("paused", [], dict(applied, step="reply"), [], {}),
            ("needs check", [], applied, [], verified),
            ("needs check", [], applied, changes, dict(verified, checked=None)),
            ("needs check", [], applied, changes, dict(verified, current="different")),
            ("done", [], applied, changes, verified),
            ("stale", [], applied, changes, dict(verified, files={})),
            ("stale", ["reverted"], applied, changes, verified),
            ("stale", ["needs check", "stale"], applied, changes, verified),
            ("needs check", ["done", "needs check"], applied, changes, verified),
            ("stale", ["needs check"], applied, changes, dict(verified, files={})),
            ("blocked", ["needs check"], None, [], {}),
            ("stale", [], applied, [dict(changes[0], state="undone")], verified),
        ]:
            with self.subTest(expected=expected, evidence=evidence):
                self.assertEqual(
                    goals.step_state(deps, task, rows, **evidence), expected
                )
        for state in (
            "running",
            "paused",
            "interrupted",
            "cancelled",
            "reverted",
            "pending",
        ):
            expected = "paused" if state in ("interrupted", "pending") else state
            self.assertEqual(goals.step_state([], dict(applied, state=state)), expected)
