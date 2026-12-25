"""Rewind is scoped to a saved chat, even across restarts and manual edits."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import rewind


class Rewind(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = folder / "project"
        self.root.mkdir()
        self.file = self.root / "config.py"
        self.file.write_text("a=1\n")
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(folder),
                CONTINUUM_HOME=str(folder / "db"),
                NO_COLOR="1",
                CONTINUUM_SIMPLE="1",
            )
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.yes = self.enterContext(patch.object(app, "yes", return_value=True))
        self.s = self.open()
        self.edit("Set a to two", "a=2\n")
        self.source = self.s.store.id

    def open(self, root=None):
        session = app.Session(root or self.root)
        self.addCleanup(session.store.db.close)
        return session

    def edit(self, text, content, extra=None):
        self.s.log("user", text, kind="request")
        self.s.log("assistant", "Edited", kind="reply", implementation=None)
        self.s.files[self.file.name] = content
        if extra:
            self.s.files.update(extra)
        self.s.save(step="proposal")
        self.s.apply()

    def run_line(self, line):
        with redirect_stdout(io.StringIO()) as stream:
            self.s.command(line)
        return stream.getvalue()

    def test_preview_cancel_and_legacy_time(self):
        text = self.run_line("/rewind")
        self.assertIn("Set a to two", text)
        self.assertIn("config.py", text)
        self.assertRegex(text, r"\d\d:\d\d:\d\d")
        self.yes.assert_not_called()
        self.yes.return_value = False
        preview = self.run_line("/rewind 1 both")
        self.assertIn("-a=2", preview)
        self.assertIn("+a=1", preview)
        self.assertEqual(self.file.read_text(), "a=2\n")
        self.assertEqual(self.s.store.id, self.source)
        self.s.history[0].pop("rewind_at")
        self.s.save()
        self.assertIn("time unavailable", self.run_line("/rewind list"))

    def test_restart_rewind_and_return_to_original(self):
        first = list(self.s.history)
        self.edit("Three", "a=3\n", {"new.py": "ok=True\n"})
        original = list(self.s.history)
        self.file.write_text("a=3\n# user\n")
        self.run_line("/rewind 2 both")
        fork = self.s.store.id
        self.assertNotEqual(fork, self.source)
        self.assertEqual(self.s.history, first)
        self.assertEqual(self.file.read_text(), "a=2\n# user\n")
        self.assertFalse((self.root / "new.py").exists())
        self.assertEqual(len(self.s.store.active()), 1)
        self.assertEqual(
            rewind._chat(self.s.store, self.source)["history"],
            json.dumps(original, ensure_ascii=False),
        )
        self.s = self.open()
        self.s.resume(str(fork))
        self.file.write_text("a=2\n# user\n# more\n")
        self.run_line("/rewind undo")
        self.assertEqual(self.s.store.id, self.source)
        self.assertEqual(self.s.history, original)
        self.assertEqual(self.file.read_text(), "a=3\n# user\n# more\n")
        self.assertEqual((self.root / "new.py").read_text(), "ok=True\n")
        self.assertEqual(len(self.s.store.active()), 3)
        self.assertEqual(self.s.store.latest_id(), self.source)
        with self.assertRaises(ValueError):
            self.run_line("/rewind undo")

    def test_a_file_made_and_deleted_in_between(self):
        self.edit("New", "a=3\n", {"new.txt": "ok\n"})
        self.run_line("/delete new.txt")
        self.run_line("/rewind 2 files")
        self.assertEqual(self.file.read_text(), "a=2\n")
        self.assertFalse((self.root / "new.txt").exists())
        self.run_line("/rewind undo")
        self.assertEqual(self.file.read_text(), "a=3\n")

    def test_files_only_groups_multiple_versions_and_restores_tasks(self):
        self.edit("Three", "a=3\n")
        original = list(self.s.history)
        self.run_line("/rewind 1 files")
        self.assertEqual(self.s.history, original)
        self.assertEqual(self.s.store.id, self.source)
        self.assertEqual(self.file.read_text(), "a=1\n")
        states = lambda: [
            r[0] for r in self.s.store.db.execute("SELECT state FROM tasks")
        ]
        self.assertEqual(states(), ["reverted"] * 2)
        self.run_line("/rewind undo")
        self.assertEqual(states(), ["completed"] * 2)
        self.assertEqual(self.file.read_text(), "a=3\n")
        self.s.command("/undo")
        self.assertEqual(self.file.read_text(), "a=2\n")

    def test_chat_only_does_not_replay_memory_or_touch_disk(self):
        first = list(self.s.history)
        self.edit("Three", "a=3\n")
        self.file.write_text("personal\n")
        self.run_line("/rewind 2 chat")
        self.assertEqual(self.s.history, first)
        self.assertEqual(
            self.s.store.db.execute(
                "SELECT entries FROM decision_scans WHERE chat=?", (self.s.store.id,)
            ).fetchone()[0],
            len(first),
        )
        self.assertEqual(self.file.read_text(), "personal\n")
        self.assertEqual(len(self.s.store.active()), 2)
        self.run_line("/rewind undo")
        self.assertEqual(self.s.store.id, self.source)
        self.assertEqual(self.file.read_text(), "personal\n")

    def test_conflict_is_all_or_nothing(self):
        self.edit("Three", "a=3\n", {"b.py": "n=1\n"})
        self.file.write_text("a=4\n")
        with self.assertRaises(ValueError):
            self.run_line("/rewind 1 both")
        self.yes.assert_not_called()
        self.assertEqual(self.file.read_text(), "a=4\n")
        self.assertTrue((self.root / "b.py").exists())
        self.assertEqual(len(self.s.store.active()), 3)

    def test_new_file_modified_after_creation(self):
        self.edit("Three", "a=3\n", {"b.py": "n=1\n"})
        b = self.root / "b.py"
        b.write_text("n=2\n")
        with self.assertRaises(ValueError):
            self.run_line("/rewind 2 files")
        self.assertEqual(b.read_text(), "n=2\n")
        self.assertEqual(self.file.read_text(), "a=3\n")

    def test_file_race_after_preview(self):
        def race(_):
            self.file.write_text("a=2\n# manual\n")
            return True

        self.yes.side_effect = race
        with self.assertRaises(ValueError):
            self.run_line("/rewind 1 both")
        self.assertEqual(len(self.s.store.active()), 1)
        self.assertIn("# manual", self.file.read_text())

    def test_inflight_write_error_compensates_previous_file(self):
        self.edit("Three", "a=3\n", {"b.py": "n=1\n"})
        real = rewind.write
        calls = []

        def interrupt(*args, **options):
            calls.append(args[1])
            if len(calls) == 2:
                raise KeyboardInterrupt
            real(*args, **options)

        with (
            patch.object(rewind, "write", interrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.run_line("/rewind 1 both")
        self.assertEqual(self.file.read_text(), "a=3\n")
        self.assertEqual((self.root / "b.py").read_text(), "n=1\n")
        self.assertEqual(len(self.s.store.active()), 3)
        self.assertFalse(
            self.s.store.db.execute("SELECT 1 FROM rewind_intents").fetchall()
        )

    def test_no_rewind_over_newer_chat(self):
        original = self.s
        self.s = self.open()
        self.edit("Another terminal", "a=4\n")
        self.s = original
        with self.assertRaisesRegex(ValueError, "newer edit"):
            self.run_line("/rewind 1 files")
        self.assertEqual(self.file.read_text(), "a=4\n")

    def test_changed_revision_blocks_confirmation(self):
        other = self.open()
        other.resume(str(self.source))

        def race(_):
            other.log("user", "one more", kind="request")
            other.save()
            return True

        self.yes.side_effect = race
        with self.assertRaisesRegex(ValueError, "Another terminal"):
            self.run_line("/rewind 1 both")
        self.assertEqual(self.file.read_text(), "a=2\n")

    def test_undo_cannot_overwrite_a_new_fork_entry(self):
        self.run_line("/rewind 1")
        self.s.log("user", "new work", kind="request")
        self.s.save()
        with self.assertRaisesRegex(ValueError, "Chat changed"):
            self.run_line("/rewind undo")
        self.assertEqual(self.s.history[0]["content"], "new work")

    def test_project_isolation_and_mode(self):
        self.s.mode = "plan"
        with self.assertRaisesRegex(ValueError, "plan mode"):
            self.run_line("/rewind 1 files")
        self.s.mode = "isolated"
        self.run_line("/rewind 1 files")
        other = self.root.parent / "other"
        other.mkdir()
        self.s = self.open(other)
        self.s.log("user", "unrelated", kind="request")
        self.s.save()
        with self.assertRaisesRegex(ValueError, "No reversible"):
            self.run_line("/rewind undo")
        self.assertEqual(self.file.read_text(), "a=1\n")

    def test_invalid_or_pending(self):
        for arg in ("0", "-1", "55", "1 what", "1 files extra"):
            with self.assertRaises(ValueError):
                self.run_line("/rewind " + arg)
        self.s.files["unapplied.py"] = "n=1"
        with self.assertRaisesRegex(ValueError, "pending"):
            self.run_line("/rewind 1")
        self.yes.assert_not_called()

    def test_exclusions_and_symlink_block_changes(self):
        rules = self.root / ".agentignore"
        rules.write_text("config.py\n")
        with self.assertRaises(ValueError):
            self.run_line("/rewind 1")
        rules.unlink()
        other = self.root.parent / "outside.py"
        self.file.rename(other)
        self.file.symlink_to(other)
        with self.assertRaises(ValueError):
            self.run_line("/rewind 1")
        self.assertEqual(other.read_text(), "a=2\n")

    def test_role_change_during_approval_stops_writes(self):
        def switch(_):
            self.s.mode = "plan"
            return True

        self.yes.side_effect = switch
        with self.assertRaisesRegex(ValueError, "Session changed"):
            self.run_line("/rewind 1")
        self.assertEqual(self.file.read_text(), "a=2\n")

    def test_partial_recovery_preserves_new_manual_edit(self):
        self.edit("Three", "a=3\n", {"b.py": "n=1\n"})
        other = self.root / "b.py"

        def interrupted(*args, **options):
            if args[1] == "b.py":
                other.write_text("n=4\n")
                raise KeyboardInterrupt

        with (
            patch.object(rewind, "write", interrupted),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.run_line("/rewind 1 both")
        self.assertEqual(other.read_text(), "n=4\n")
        self.assertEqual(len(self.s.store.active()), 3)

    def test_new_session_scans_after_recovering_interrupted_files(self):
        store = self.s.store
        with store.db:
            store.db.execute(
                "INSERT INTO rewind_intents VALUES(?,?,1)",
                (
                    store.key,
                    json.dumps([{"name": "config.py", "old": "a=2\n", "new": "a=1\n"}]),
                ),
            )
        self.file.write_text("a=1\n")
        recovered = self.open()
        self.assertEqual(recovered.base["config.py"], self.file.read_text())
        self.assertEqual(self.file.read_text(), "a=2\n")

    def test_changed_file_after_undo_preview(self):
        self.run_line("/rewind 1 files")

        def change(_):
            self.file.write_text("a=7\n")
            return True

        self.yes.side_effect = change
        with self.assertRaises(ValueError):
            self.run_line("/rewind undo")
        self.assertEqual(self.file.read_text(), "a=7\n")

    def test_recreated_file_blocks_undo_without_partial_write(self):
        self.edit("Three", "a=3\n", {"b.py": "n=1\n"})
        self.run_line("/rewind 1 files")
        (self.root / "b.py").write_text("n=9\n")
        with self.assertRaises(ValueError):
            self.run_line("/rewind undo")
        self.assertEqual(self.file.read_text(), "a=1\n")
        self.assertEqual((self.root / "b.py").read_text(), "n=9\n")
