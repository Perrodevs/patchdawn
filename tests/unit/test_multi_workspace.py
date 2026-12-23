"""Scoped repository commands, tested without network or developer account state."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from continuum_code.core.app import Session
from continuum_code.models.providers import Model
from continuum_code.workspace import multi_workspace as mw


class Workspaces(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.base / "private"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.ui, self.api = self.base / "ui", self.base / "api dir"
        self.ui.mkdir()
        self.api.mkdir()
        (self.ui / "main.py").write_text("def header(): return 1")
        (self.api / "main.py").write_text("def backend(): return 2")
        self.s = self.session(self.ui)
        self.cmd(f"add api {self.api}")

    def session(self, path):
        obj = Session(path)
        self.addCleanup(obj.store.db.close)
        return obj

    def cmd(self, arg, yes=lambda _: True):
        mw.workspace_command(self.s, arg, yes)

    def test_scope_and_restart(self):
        self.cmd("depends home api")
        self.assertEqual(mw.graph(self.session(self.ui))["home"], ["api"])
        self.assertEqual(list(mw.graph(self.session(self.api))), ["home"])
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.cmd("depends api home")
        self.cmd("access api edit", lambda _: False)
        with self.assertRaises(ValueError):
            mw.project(self.s, "api", write=True)
        self.cmd("access api edit")
        self.assertEqual(mw.project(self.session(self.ui), "api", write=True), self.api)
        self.s.mode = "plan"
        with self.assertRaises(ValueError):
            mw.project(self.s, "api", write=True)
        self.cmd("remove api")
        self.assertEqual(mw.graph(self.s), {"home": []})
        self.assertTrue(self.api.is_dir())

    def test_folder_boundaries(self):
        sub = self.api / "folder"
        sub.mkdir()
        for path in [sub, self.base, self.base / "private", self.ui]:
            with self.assertRaises(ValueError):
                self.cmd(f"add other {path}")
        self.api.rename(self.base / "old")
        self.api.mkdir()
        with self.assertRaisesRegex(ValueError, "replaced"):
            self.cmd("index api")
        self.cmd("remove api")

    def test_switch_and_index_isolation(self):
        self.s.command("/workspace switch api")
        self.cmd("index backend")
        self.assertIn("definition · backend", self.out.getvalue())
        self.assertFalse(self.s.index.entries)
        self.cmd("index backend")
        self.assertIn("0 parsed", self.out.getvalue())
        self.cmd("switch home")
        self.cmd("index header")
        self.assertIn("definition · header", self.out.getvalue())
        self.assertFalse(list(self.s.index.matches("backend")))
        self.assertEqual(self.s.root, self.ui)
        self.assertFalse(self.s.history)

    def test_git_never_discovers_parent(self):
        with patch("continuum_code.core.app.git_status") as status:
            with self.assertRaises(ValueError):
                self.cmd("git api")
            status.assert_not_called()
            (self.api / ".git").mkdir()
            self.cmd("git api")
            status.assert_called_once_with(self.api)

    def test_scoped_analysis_and_stage(self):
        self.s.log("user", "Secret anchor conversation")
        self.s.save()
        response = {
            "reply": "help",
            "edits": [{"file": "main.py", "before": "return 2", "after": "return 3"}],
        }
        with patch.object(mw, "propose", return_value=response) as model:
            self.cmd("switch api")
            self.cmd("chat inspect", lambda _: False)
            with self.assertRaises(ValueError):
                self.cmd("stage update")
            model.assert_not_called()
            self.cmd("chat inspect")
            self.assertNotIn("header", str(model.call_args))
            self.assertNotIn("Secret anchor", str(model.call_args))
            self.assertFalse(self.s.pending())
            self.cmd("access api edit")
            self.cmd("stage update")
            self.cmd("chats")
            other = self.session(self.api)
            history, pending = other.store.load(other.store.latest_id())
            self.assertIn("return 3", pending["main.py"][1])
            self.assertIn("inspect", str(history))
            self.assertIn("return 2", (self.api / "main.py").read_text())
            self.assertNotIn("inspect", str(self.s.history))
            self.cmd("new")
            self.assertFalse(self.s.workspace_chats)

    def test_scoped_recall_even_with_sharing_enabled(self):
        from continuum_code.memory import project_memory

        api = self.session(self.api)
        project_memory.records(self.s.store, "remember", "database = SQLite")
        project_memory.records(api.store, "remember", "database = PostgreSQL")
        self.cmd("sharing api on")
        self.cmd("sharing home on")
        with patch.object(mw, "propose", return_value={"reply": "ok"}) as model:
            for alias, choice in (("api", "PostgreSQL"), ("home", "SQLite")):
                self.cmd("switch " + alias)
                self.cmd("chat Which database?")
                self.assertEqual(
                    [r["choice"] for r in model.call_args.kwargs["decisions"]], [choice]
                )
            project_memory.records(api.store, "off")
            self.cmd("switch api")
            self.cmd("chat Which database?")
            self.assertFalse(model.call_args.kwargs["decisions"])
            project_memory.records(api.store, "on")
            project_memory.records(api.store, "remember", "database = MySQL")
            with self.assertRaisesRegex(ValueError, "conflicting"):
                self.cmd("chat Which database?")
            self.assertEqual(model.call_count, 3)

    def test_share_one_time(self):
        command = "share home:main.py api:main.py | compare"
        with (
            patch.object(mw, "ask", return_value={"reply": "result"}) as ask,
            patch.object(mw.Budget, "for_model", return_value=mw.Budget()),
        ):
            with self.assertRaises(ValueError):
                self.cmd(command)
            self.cmd("sharing home on")
            self.cmd("sharing api on")
            self.cmd(command, lambda _: False)
            ask.assert_not_called()
            self.cmd(command)
            self.assertIn("backend", str(ask.call_args))
            self.assertIn("header", str(ask.call_args))
            self.assertTrue(ask.call_args.kwargs["review_only"])
            self.assertFalse(self.s.history)
            self.assertFalse(self.s.store.latest_id())
            self.assertFalse(self.s.pending())
            self.s.model = Model("OpenAI", "external")
            with self.assertRaises(ValueError):
                self.cmd(command)
            ask.assert_called_once()

    def test_approved_file_must_be_unchanged(self):
        self.cmd("sharing home on")
        self.cmd("sharing api on")
        confirm = Mock(
            side_effect=lambda _: (self.api / "main.py").write_text("other=1")
        )
        with (
            patch.object(mw, "ask") as send,
            patch.object(mw.Budget, "for_model", return_value=mw.Budget()),
        ):
            with self.assertRaisesRegex(ValueError, "changed"):
                self.cmd("share home:main.py api:main.py | compare", confirm)
            send.assert_not_called()
            for value in ["password='example'", ""]:
                (self.api / "main.py").write_text(value)
                if not value:
                    (self.api / ".continuumignore").write_text("main.py")
                with self.assertRaises(ValueError):
                    self.cmd("share home:main.py api:main.py | compare", confirm)
            confirm.assert_called_once()
