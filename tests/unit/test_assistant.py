import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, assistant, profiles
from continuum_code.memory.context_window import Budget
from continuum_code.models import evaluation, providers
from continuum_code.terminal import console_view as view
from continuum_code.workspace.project_rules import Rules


class AssistantTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(folder / "private"))
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.s = app.Session(folder)
        self.addCleanup(lambda: self.s.store.db.close())

    def test_ephemeral_question_without_history(self):
        with patch.object(
            providers,
            "ask",
            return_value={"reply": "Hi", "edits": [{"file": "bad"}], "read": "a.py"},
        ) as ask:
            self.s.command("/btw What time?")
            self.assertEqual(self.s.history, [])
            self.assertIsNone(self.s.store.latest_id())
            self.assertFalse(self.s.pending())
            self.assertEqual(ask.call_args.args[1][-1]["content"], "What time?")

    def test_paste_and_ctrl_j(self):
        editor = view.Composer()
        for k in "abc\ndef":
            self.assertFalse(editor.edit(k))
        self.assertEqual(editor.text, "abc\ndef")
        self.assertTrue(editor.edit("\r"))

    def test_mentions_only_in_snapshot(self):
        files = {
            "a.py": "unrelated\nselected\nprivate\n",
            "B b.md": "notes",
            "AGENTS.md": "rules",
        }
        context, seen = providers.excerpts(
            files, 'check @a.py#2-2 @"B b.md"', "", Budget()
        )
        self.assertIn("selected", context)
        self.assertEqual(seen, ["a.py", "B b.md"])
        for x in ("unrelated", "private", "rules"):
            self.assertNotIn(x, context)
        for task in ("@../a.py", "@AGENTS.md", "@a.py#0", "@a.py#3-1", "@a.py#4"):
            with self.assertRaises(ValueError):
                providers.mentioned(files, task)
        self.assertFalse(providers.mentioned(files, "talk to a@b.com"))

    def test_clipboard_is_explicit(self):
        self.s.log("assistant", "example", kind="reply")
        self.s.log("user", "other")
        with (
            patch("continuum_code.core.desktop.MAC", True),
            patch.object(assistant.subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            self.s.command("/copy")
            self.assertEqual(run.call_args.args[0], ["/usr/bin/pbcopy"])
            self.assertEqual(run.call_args.kwargs["input"], b"example")

    def test_privacy_is_read_only(self):
        with (
            patch.object(assistant.subprocess, "run") as run,
            patch.dict(os.environ, OPENAI_API_KEY="never-print-this"),
        ):
            run.return_value.stdout = "n*:1234\nn127.0.0.1:11434\n"
            report = "\n".join(assistant.privacy(self.s))
            self.assertIn("Warning", report)
            self.assertIn("loopback only", report)
            self.assertIn("api.openai.com", report)
            self.assertNotIn("never-print-this", report)
        rules = Rules({"AGENTS.md": "normal\nhid\u200bden"})
        self.assertIn(
            "invisible control characters on lines 2",
            "\n".join(rules._preview("AGENTS.md", None)),
        )

    def test_grouped_regression(self):
        a = evaluation.TASKS[0]
        b = next(t for t in evaluation.TASKS if t.kind != a.kind)

        def row(one, two):
            return {
                "id": 1,
                "suite": evaluation.SUITE,
                "results": json.dumps({a.name: [one, 1], b.name: [two, 1]}),
                "seconds": 1,
                "version": "same",
                "settings": "same",
            }

        output = "\n".join(
            evaluation.difference(row("pass", "edit"), row("edit", "pass"))
        )
        self.assertIn(a.kind + " · 1 → 0 of 1 · regression · no tasks passed", output)

    def test_remember_only_after_approval(self):
        with (
            patch.object(view, "ask", return_value="Short answers"),
            patch.object(view, "approval", side_effect=["n", "y", "y"]),
        ):
            self.s.command("/profile learn")
            self.assertFalse(profiles.choose("Balanced").preference)
            self.s.command("/profile learn")
            self.assertIn(
                "Short answers",
                providers.profile_system(profiles.choose("Balanced"), False),
            )
            self.s.command("/profile forget")
            self.assertFalse(profiles.choose("Balanced").preference)
