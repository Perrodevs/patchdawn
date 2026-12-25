"""Interrupt the actual writer on disposable projects, never the user's CLI."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.memory import storage
from continuum_code.memory.context_window import Budget

CRASH = """
import os, sys
from pathlib import Path
from continuum_code.memory import storage
from continuum_code.core.app import Session
from continuum_code.workspace import placing

s = Session(Path(sys.argv[1]))
s.files.update({"a.py":"a=2","b.py":"b=2"})
if len(sys.argv) > 3:
    s.files["c.py"] = "c=2"
def stop(*args, **options):
    os._exit(81)
phase = sys.argv[2]
if phase == "before":
    storage.write = stop
elif phase == "link":
    os.link = stop
elif phase == "replace":
    placing.exchange = stop
elif phase == "swapped":
    # The new text is in place and the old file has a hidden name.
    placing._approved = stop
elif phase == "renamed":
    # The same on a disk that cannot swap, with nothing in place.
    placing.exchange = lambda *args: False
    placing._name = stop
elif phase == "linked":
    # The new file is in place and its hidden copy still exists.
    real = os.unlink
    def unlink(name, dir_fd=None):
        if os.stat(name, dir_fd=dir_fd).st_nlink == 2:
            stop()
        real(name, dir_fd=dir_fd)
    os.unlink = unlink
elif phase == "after":
    s.store.finish = stop
elif phase == "inside":
    original = s.store._acknowledge
    def interrupted(number):
        original(number)
        stop()
    s.store._acknowledge = interrupted
elif phase == "saved":
    s.store.applied_event = stop
s.apply()
"""


class Recovery(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(folder / "state")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.enterContext(patch("builtins.input", return_value="s"))
        self.root = folder / "Project temporal"
        self.root.mkdir()
        self.a, self.b = self.root / "a.py", self.root / "b.py"
        self.a.write_text("a=1")
        self.b.write_text("b=1")

    def session(self):
        session = Session(self.root)
        self.addCleanup(session.store.db.close)
        return session

    def crash(self, phase, *extra):
        result = subprocess.run(
            [sys.executable, "-B", "-c", CRASH, str(self.root), phase, *extra],
            cwd=Path(__file__).resolve().parents[2],
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 81)

    def check_partial(self):
        self.assertEqual(self.a.read_text(), "a=2")
        self.assertEqual(self.b.read_text(), "b=1")
        with patch("continuum_code.memory.storage.write") as writer:
            s = self.session()
            row = s.store.sessions()[0]
            self.assertEqual(json.loads(row["pending"]), {"b.py": ["b=1", "b=2"]})
            s.command("/resume")
            self.assertEqual(len(s.store.active()), 1)
            self.assertEqual(len(s.pending()), 1)
            self.assertEqual(len([x for x in s.history if "change_id" in x]), 1)
            writer.assert_not_called()
        self.assertEqual(
            s.store.db.execute("SELECT count(*) FROM applying").fetchone()[0], 0
        )
        with patch(
            "continuum_code.memory.storage.write", wraps=storage.write
        ) as writer:
            s.command("/apply")
            self.assertEqual([call.args[1] for call in writer.call_args_list], ["b.py"])
        self.assertEqual(len(s.store.active()), 2)
        s.command("/undo a.py")
        s.command("/undo b.py")
        self.assertEqual(self.a.read_text(), "a=1")
        self.assertEqual(self.b.read_text(), "b=1")
        again = self.session()
        again.command("/resume")
        self.assertFalse(again.pending() or again.store.active())

    def test_three_file_recovery_and_batch_undo(self):
        c = self.root / "c.py"
        c.write_text("c=1")
        for phase in ("before", "after", "inside"):
            with self.subTest(phase=phase):
                self.crash(phase, "three")
                s = self.session()
                s.command("/resume")
                expected = (
                    {"a.py", "b.py", "c.py"} if phase == "before" else {"b.py", "c.py"}
                )
                self.assertEqual(set(s.pending()), expected)
                with patch(
                    "continuum_code.memory.storage.write", wraps=storage.write
                ) as writer:
                    s.command("/apply")
                    self.assertCountEqual(
                        [call.args[1] for call in writer.call_args_list], expected
                    )
                self.assertEqual(len(s.store.last_batch()), 3)
                s.command("/batch undo")
                self.assertEqual(
                    [f.read_text() for f in (self.a, self.b, c)], ["a=1", "b=1", "c=1"]
                )
                self.assertFalse(s.pending() or s.store.active())

    def test_death_before_replace_requires_new_approval(self):
        self.crash("before")
        s = self.session()
        s.resume("")
        self.assertEqual(len(s.pending()), 2)
        self.assertFalse(s.store.active())
        self.assertEqual(self.a.read_text(), "a=1")
        with (
            patch("builtins.input", return_value="n"),
            patch("continuum_code.memory.storage.write") as writer,
        ):
            s.command("/apply")
            writer.assert_not_called()
        s.command("/apply")
        self.assertEqual(len(s.store.active()), 2)

    def check_no_hidden_copy(self, phase, *extra):
        self.crash(phase, *extra)
        self.assertEqual(len(list(self.root.glob(".continuum-*"))), 1)
        other = self.root / (".continuum-" + "a" * 24)
        other.write_text("mine")
        (self.root / ".continuum-notes").write_text("")
        self.session()
        hidden = {p.name for p in self.root.glob(".continuum-*")}
        self.assertEqual(hidden, {other.name, ".continuum-notes"})
        self.assertEqual(other.read_text(), "mine")

    def test_death_before_rename_leaves_no_hidden_copy(self):
        self.check_no_hidden_copy("replace")

    def test_death_in_the_middle_brings_the_old_file_back(self):
        for phase in ("swapped", "renamed"):
            with self.subTest(phase=phase):
                self.crash(phase)
                hidden = [p.read_text() for p in self.root.glob(".continuum-*")]
                self.assertTrue({"a=1", "b=1"} & set(hidden))
                self.session()
                self.assertEqual(
                    [self.a.read_text(), self.b.read_text()], ["a=1", "b=1"]
                )
                self.assertEqual(list(self.root.glob(".continuum-*")), [])

    def test_a_save_after_death_in_the_middle_is_kept(self):
        self.crash("renamed")
        self.a.write_text("mine")
        self.session()
        self.assertEqual(self.a.read_text(), "mine")
        self.assertEqual((self.root / "a.py.kept").read_text(), "a=1")

    def test_death_before_new_file_leaves_no_hidden_copy(self):
        self.check_no_hidden_copy("link", "new")
        self.assertFalse((self.root / "c.py").exists())

    def test_death_after_new_file_leaves_no_hidden_copy(self):
        self.check_no_hidden_copy("linked", "new")
        self.assertEqual((self.root / "c.py").read_text(), "c=2")

    def test_death_after_replace(self):
        self.crash("after")
        self.check_partial()

    def test_resume_in_preexisting_terminal_recovers_journal(self):
        other = self.session()
        self.crash("after")
        other.command("/resume")
        self.assertEqual(len(other.undo), 1)
        self.assertEqual(set(other.pending()), {"b.py"})
        other.command("/apply")
        self.assertEqual(self.b.read_text(), "b=2")
        self.assertEqual(len(other.store.active()), 2)

    def test_death_during_sqlite_transaction(self):
        self.crash("inside")
        self.check_partial()

    def test_death_after_transaction_before_ui_update(self):
        self.crash("saved")
        self.check_partial()

    def test_undo_before_resume_never_resurrects_change(self):
        self.crash("after")
        other = self.session()
        old_id = other.store.sessions()[0]["id"]
        other.command("/undo a.py")
        resumed = self.session()
        resumed.command(f"/resume {old_id}")
        self.assertEqual(set(resumed.pending()), {"b.py"})
        resumed.command("/apply")
        self.assertEqual(self.a.read_text(), "a=1")
        self.assertEqual(self.b.read_text(), "b=2")

    def test_conflicting_manual_edit_after_crash(self):
        self.crash("after")
        self.a.write_text("# manual")
        s = self.session()
        s.resume("")
        s.command("/status")
        self.assertIn("Waiting, but your file changed · a.py", self.out.getvalue())
        self.assertIn("Waiting for you · b.py", self.out.getvalue())
        self.assertFalse(s.store.active())
        with self.assertRaises(ValueError):
            s.command("/apply")
        self.assertEqual(self.a.read_text(), "# manual")
        self.assertEqual(self.b.read_text(), "b=1")
        s.command("/apply b.py")
        s.command("/discard a.py")
        self.assertEqual(self.a.read_text(), "# manual")
        self.assertEqual(self.b.read_text(), "b=2")

    def test_ctrl_c_after_replace_syncs_current_session(self):
        s = self.session()
        s.files.update({"a.py": "a=2", "b.py": "b=2"})
        original = storage.write

        def interrupt(*args, **options):
            original(*args, **options)
            raise KeyboardInterrupt

        with (
            patch("continuum_code.memory.storage.write", side_effect=interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            s.apply()
        self.assertEqual(set(s.pending()), {"b.py"})
        self.assertEqual(len(s.undo), 1)
        s.store.check_revision()
        s.apply()
        self.assertEqual(len(s.store.active()), 2)
        self.assertEqual(s.history, json.loads(s.store.sessions()[0]["history"]))

    def test_interruption_after_commit_with_new_file(self):
        s = self.session()
        s.files["nuevo.py"] = "nuevo"
        commit = s.store.commit

        def interrupt(*args, **options):
            commit(*args, **options)
            raise KeyboardInterrupt

        with (
            patch.object(s.store, "commit", side_effect=interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            s.apply()
        self.assertFalse(s.pending())
        s.command("/undo nuevo.py")
        self.assertFalse((self.root / "nuevo.py").exists())

    def test_concurrent_save_blocked_during_write(self):
        s = self.session()
        other = self.session()
        s.files["a.py"] = "a=2"
        original = storage.write

        def race(*args, **options):
            history, pending = other.store.load(s.store.id)
            with self.assertRaisesRegex(ValueError, "Another terminal"):
                other.store.save(history, pending)
            original(*args, **options)

        with patch("continuum_code.memory.storage.write", side_effect=race):
            s.apply()
        self.assertEqual(self.a.read_text(), "a=2")
        self.assertFalse(s.pending())
        with self.assertRaises(ValueError):
            other.store.check_revision()

    def test_stale_undo_stops_before_write(self):
        s = self.session()
        s.files["a.py"] = "a=2"
        s.apply()
        other = self.session()
        other.resume("")
        other.log("user", "mensaje desde otra terminal")
        other.save()
        with (
            self.assertRaisesRegex(ValueError, "Another terminal"),
            patch("continuum_code.memory.storage.write") as writer,
        ):
            s.command("/undo a.py")
        writer.assert_not_called()
        self.assertEqual(self.a.read_text(), "a=2")

    def test_undo_requires_latest_backup_for_file(self):
        s = self.session()
        s.files["a.py"] = "a=2"
        s.apply()
        first = s.store.active()[0]["id"]
        s.files["a.py"] = "a=3"
        s.apply()
        with self.assertRaisesRegex(ValueError, "Backup changed"):
            s.store.commit("a.py", "a=3", "a=1", first)
        self.assertEqual(self.a.read_text(), "a=3")
