"""Every line has an origin, and the record holds no credentials."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import origins
from continuum_code.models import providers

# Built in parts so that no scanner takes this file for a real leak.
SECRET = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
TEST = (
    "import unittest, shop\nclass T(unittest.TestCase):\n"
    " def test(self): self.assertTrue(shop.total([1]) is not None)\n"
)


class Origins(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = base / "data"
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.data)))
        self.root = base / "project"
        self.root.mkdir()
        self.file = self.root / "shop.py"
        self.file.write_text("def total(items):\n    return 0\n")
        (self.root / "test_shop.py").write_text(TEST)
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.s = self.open()

    def open(self):
        session = app.Session(self.root)
        session.model = providers.Model()
        self.addCleanup(session.store.db.close)
        return session

    def run_command(self, line):
        out = io.StringIO()
        with redirect_stdout(out):
            self.s.command(line)
        return out.getvalue()

    def change(self, request, before, after, reply="I changed it."):
        edit = {"file": "shop.py", "before": before, "after": after}
        answer = {"reply": reply, "read": "", "edits": [edit]}
        with patch("continuum_code.models.providers.ask", return_value=answer):
            return self.run_command(request)

    def owners(self):
        rows = origins._writes(self.s.store, "shop.py")
        return origins.owners(rows, self.file.read_text())

    def test_each_line_leads_to_its_message_tests_and_approval(self):
        self.change("Return the sum of items", "return 0", "return sum(items)")
        self.change(
            "Add a count",
            "def total",
            "def count(x):\n    return len(x)\n\n\ndef total",
        )
        self.assertEqual(self.owners(), [2, 2, 2, 2, None, 1])
        out = self.run_command("/why shop.py")
        self.assertIn("Lines 5 · already there", out)
        first, second = (
            out.index("Lines 1-4 · change 2"),
            out.index("Lines 6 · change 1"),
        )
        self.assertIn("You asked · Add a count", out[first:second])
        self.assertNotIn("Add a count", out[second:])
        for text in (
            "Return the sum of items",
            "I changed it.",
            "OK · tests",
            "approved",
        ):
            self.assertIn(text, out[second:])
        out = self.run_command("/why shop.py:6")
        self.assertIn("return sum(items)", out)
        self.assertIn("Return the sum", out)
        self.assertNotIn("Add a count", out)

    def test_manual_edits_undo_and_rewind_keep_the_right_owner(self):
        self.change("Return the sum of items", "return 0", "return sum(items)")
        self.file.write_text("# mine\n" + self.file.read_text())
        self.assertEqual(self.owners(), [0, None, 1])
        self.s.reset()
        self.change("Ignore empty", "return sum(items)", "return sum(items or [])")
        self.assertEqual(self.owners(), [0, None, 2])
        self.run_command("/undo shop.py")
        self.assertEqual(self.owners(), [0, None, 1])
        out = self.run_command("/why shop.py")
        self.assertIn("written outside PatchDawn", out)
        self.assertIn("no line left · 2 undone", out)

    def test_rewind_returns_the_first_owners(self):
        self.change("Return the sum of items", "return 0", "return sum(items)")
        self.change("Ignore empty", "return sum(items)", "return sum(items or [])")
        self.run_command("/rewind 2 files")
        self.assertEqual(self.file.read_text().count("or []"), 0)
        self.assertEqual(self.owners(), [None, 1])

    def test_warnings_and_direct_mode_are_part_of_the_approval(self):
        (self.root / "test_shop.py").unlink()
        self.s.reset()
        self.change("Return the sum of items", "return 0", "return sum(items)")
        out = self.run_command("/why shop.py")
        self.assertIn("none ran on this change", out)
        self.assertIn("after this warning: No tests.", out)
        self.s.mode, self.s.permission = "direct", "full"
        self.change("Ignore empty", "return sum(items)", "return sum(items or [])")
        self.assertIn("direct mode, which you chose", self.run_command("/why shop.py"))

    def test_replay_reads_a_chat_and_repeats_nothing(self):
        self.change("Return the sum of items", "return 0", "return sum(items)")
        before = self.file.read_text()
        self.file.write_text("changed later\n")
        number = self.s.store.id
        self.run_command("/new")
        with patch("continuum_code.models.providers.ask", side_effect=AssertionError):
            out = self.run_command(f"/replay {number}")
        places = [
            out.index(text)
            for text in (
                "Return the sum",
                "Proposal",
                "Tests",
                "+    return sum(items)",
                "approved",
                "End",
            )
        ]
        self.assertEqual(places, sorted(places))
        self.assertNotEqual(self.file.read_text(), before)
        self.assertEqual(self.file.read_text(), "changed later\n")
        self.s.interactive = True
        with patch("continuum_code.terminal.console_view.ask", return_value="q") as ask:
            out = self.run_command(f"/replay {number}")
        ask.assert_called_once()
        self.assertNotIn("Applied", out)

    def test_the_record_holds_no_credentials(self):
        self.change(
            f"Return the sum, my key is {SECRET}",
            "return 0",
            "return sum(items)",
            reply=f"Done without {SECRET}",
        )
        self.assertIn("sum(items)", self.file.read_text())
        self.assertNotIn(SECRET, self.run_command("/why shop.py"))
        self.assertNotIn(SECRET, self.run_command("/replay"))
        self.s.store.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for path in self.data.rglob("*"):
            if path.is_file():
                self.assertNotIn(SECRET.encode(), path.read_bytes(), path.name)

    def test_older_changes_and_bad_requests(self):
        self.change("Return the sum of items", "return 0", "return sum(items)")
        with self.s.store.db as db:
            db.execute("DELETE FROM origins")
        self.assertIn("not recorded before 9.3", self.run_command("/why shop.py"))
        self.assertIn("already there", self.run_command("/why test_shop.py"))
        for text in ("", "nothing.py", "../x", "shop.py:99", "/etc/hosts"):
            with self.subTest(text), self.assertRaises((ValueError, OSError)):
                self.run_command("/why " + text)
        with self.assertRaises(ValueError):
            self.run_command("/replay 999")
        json.dumps(self.owners())


if __name__ == "__main__":
    unittest.main()
