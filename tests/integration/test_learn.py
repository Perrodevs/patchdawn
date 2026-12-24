"""Explanations tied to real lines, and hints that never edit."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.models import providers
from continuum_code.workspace import learn


class Learn(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "project"
        self.root.mkdir()
        self.file = self.root / "app.py"
        self.file.write_text("total = 0\nprint(total)\n")
        self.s = app.Session(self.root)
        self.s.model = providers.Model()
        self.addCleanup(self.s.store.db.close)
        self.sent = []

    def answer(self, value):
        def request(provider, path, data=None, *args, **kwargs):
            self.sent.append(data)
            return {"choices": [{"message": {"content": json.dumps(value)}}]}

        return patch.object(providers, "request", side_effect=request)

    def run_command(self, line, value, *answers):
        out = io.StringIO()
        with (
            self.answer(value),
            patch("builtins.input", side_effect=[*answers]),
            redirect_stdout(out),
        ):
            self.s.command(line)
        return out.getvalue()

    def propose(self):
        self.s.files = {
            **self.s.files,
            "app.py": "total = 0\nfor n in (1, 2):\n    total += n\nprint(total)\n",
        }

    def test_every_idea_points_to_a_changed_line(self):
        self.propose()
        reply = {
            "summary": "It adds numbers.",
            "ideas": [
                {"line": "2", "text": "This repeats the next line."},
                {"line": "2", "text": "Repeated."},
                {"line": "4", "text": "Not part of the change."},
                {"line": "99", "text": "Invented."},
            ],
        }
        out = self.run_command("/explain", reply)
        self.assertIn("app.py:2 │ for n in (1, 2):", out)
        self.assertIn("This repeats", out)
        self.assertIn("1 changed line(s) have no explanation", out)
        for text in ("Repeated.", "Not part", "Invented"):
            self.assertNotIn(text, out)
        items = self.sent[0]["response_format"]["json_schema"]["schema"]
        lines = items["properties"]["ideas"]["items"]["properties"]["line"]["enum"]
        self.assertEqual(lines, ["2", "3"])
        self.assertEqual(self.file.read_text(), "total = 0\nprint(total)\n")

    def test_an_applied_change_and_an_optional_question(self):
        self.propose()
        with redirect_stdout(io.StringIO()):
            self.s.apply()
        reply = {
            "summary": "It adds numbers.",
            "ideas": [{"line": "3", "text": "Adds n."}],
            "question": "What if the list is empty?",
            "answer": "Then total stays 0.",
        }
        out = self.run_command("/explain quiz app.py", reply, "it stays zero")
        self.assertIn("applied · change", out)
        self.assertIn("What if the list is empty?", out)
        self.assertIn("Then total stays 0.", out)
        out = self.run_command("/explain quiz", reply, "")
        self.assertNotIn("Then total stays 0.", out)
        saved = self.s.store.db.execute("SELECT history FROM chats").fetchall()
        self.assertNotIn("it stays zero", str([tuple(row) for row in saved]))

    def test_nothing_to_explain_or_no_line(self):
        with self.assertRaisesRegex(ValueError, "No change"):
            self.run_command("/explain", {})
        self.propose()
        bad = {"summary": "x", "ideas": [{"line": "40", "text": "y"}]}
        with self.assertRaisesRegex(ValueError, "did not point"):
            self.run_command("/explain", bad)
        with self.assertRaisesRegex(ValueError, "Invalid explanation"):
            self.run_command("/explain", {"summary": "x", "ideas": ["y"]})
        self.s.model = providers.Model("OpenAI", "some-model")
        with self.assertRaisesRegex(ValueError, "local model"):
            self.run_command("/explain", bad)
        self.assertEqual(len(self.sent), 2)

    def test_hints_never_edit_and_hide_long_code(self):
        self.run_command("/hints on", {})
        reply = {
            "reply": "Look at total.\n```py\na\nb\nc\nd\n```\nTry `total += n`.",
            "read": "",
            "edits": [{"file": "app.py", "before": "total = 0", "after": "total = 9"}],
        }
        out = self.run_command("add the numbers", reply)
        self.assertIn("Look at total.", out)
        self.assertIn(learn.HIDDEN, out)
        self.assertIn("Try `total += n`", out)
        self.assertIn("up to three short hints", json.dumps(self.sent[-1]["messages"]))
        self.assertFalse(self.s.pending())
        self.assertEqual(self.file.read_text(), "total = 0\nprint(total)\n")
        self.run_command("/hints off", {})
        self.assertFalse(learn.hints(self.s.store))

    def test_short_or_unfinished_blocks(self):
        short = "```\nx = 1\n```"
        self.assertEqual(learn.withhold(short), short)
        self.assertEqual(learn.withhold("a\n```py\n1\n2\n3\n"), "a\n" + learn.HIDDEN)


if __name__ == "__main__":
    unittest.main()
