"""Private exports using real session data and disposable repositories."""

import io
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from continuum_code.agents import goals
from continuum_code.core.app import Session
from continuum_code.memory import project_memory
from continuum_code.workspace import review_export as export


class ReviewExport(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = base / "private"
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.data)))
        self.enterContext(
            patch("socket.socket.connect", side_effect=AssertionError("network"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.root = base / "sample"
        self.root.mkdir()
        (self.root / "code.py").write_text("before = 1\n")
        self.session = self.open(self.root)
        self.store = self.session.store
        self.session.log(
            "user", "Decision: deployment label = ChatOnly", kind="request"
        )
        self.session.save()
        project_memory.records(self.store, "remember", "database = MemoryOnly")
        self.session.files["code.py"] = "after = 2"
        self.session.files["new file.md"] = "Added text\n"
        self.goal = goals.create(
            self.store,
            "Update database",
            [
                goals.Step("Edit database setup", ("code.py",)),
                goals.Step("Document it", ("new file.md",), (1,)),
            ],
        )

    def open(self, root):
        session = Session(root)
        self.addCleanup(session.store.db.close)
        return session

    def files(self):
        return set(self.data.rglob("*.md"))

    def save(self, arg):
        before = self.files()

        def confirm(question):
            self.assertEqual(before, self.files())
            self.preview = self.out.getvalue()
            return True

        self.out.seek(0)
        self.out.truncate()
        export.command(self.session, arg, confirm)
        (path,) = self.files() - before
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        text = path.read_bytes().decode()
        self.assertEqual(self.preview, text)
        for private in ("ChatOnly", "MemoryOnly", str(self.root), str(self.data)):
            self.assertNotIn(private, self.out.getvalue())
        return text

    def reject(self, arg):
        before = self.files()
        self.out.seek(0)
        self.out.truncate()
        with self.assertRaises(ValueError):
            export.command(
                self.session, arg, lambda _: self.fail("unsafe confirmation")
            )
        self.assertEqual(before, self.files())
        self.assertEqual(self.out.getvalue(), "")

    def test_only_plan_structure_without_memory_or_chat_updates(self):
        writes = self.store.db.total_changes
        with patch.object(
            project_memory, "records", side_effect=AssertionError("recall")
        ):
            text = self.save("goal 1")
        self.assertIn("Update database", text)
        self.assertIn("2. Document it", text)
        self.assertIn("Depends on: 1", text)
        self.assertIn("File: new file.md", text)
        self.assertNotIn("Added text", text)
        self.assertEqual(writes, self.store.db.total_changes)

    def test_pending_only_single_file_and_complete_diff(self):
        changes = self.session.pending()
        text = self.save("diff new file.md")
        self.assertIn("+Added text", text)
        self.assertNotIn("code.py", text)
        full = self.save("diff")
        self.assertIn("+Added text", full)
        self.assertIn("-before = 1\n+after = 2\n", full)
        self.assertIn(r"\ No newline at end of file", full)
        self.assertNotIn("/dev/null", full)
        self.assertEqual(changes, self.session.pending())
        self.assertEqual((self.root / "code.py").read_text(), "before = 1\n")
        self.assertFalse((self.root / "new file.md").exists())

    def test_repeated_export_never_overwrites(self):
        self.save("goal 1")
        (path,) = self.files()
        path.write_text("keep")
        self.save("goal 1")
        self.assertEqual(path.read_text(), "keep")

    def test_denial_and_keyboard_interrupt_never_write(self):
        for arg in ("goal 1", "diff"):
            export.command(self.session, arg, lambda _: False)
            with self.assertRaises(KeyboardInterrupt):
                export.command(self.session, arg, Mock(side_effect=KeyboardInterrupt))
            self.assertFalse(self.files())

    def test_invalid_arguments_empty_changes_and_project_isolation(self):
        other = self.root.parent / "other"
        other.mkdir()
        goals.create(self.open(other).store, "Other goal", [goals.Step("Private task")])
        for arg in (
            "",
            "chat",
            "goal",
            "goal -1",
            "goal 0",
            "goal 2",
            "goal 1 extra",
            "diff ../code.py",
            "diff missing",
        ):
            self.reject(arg)
        self.session.reset()
        self.reject("diff")

    def test_exclusions_apply_even_after_plan_creation(self):
        for filename in (".gitignore", ".continuumignore"):
            (self.root / filename).write_text("code.py\n")
            self.reject("goal 1")
            self.reject("diff")
            self.save("diff new file.md")
            (self.root / filename).unlink()

    def test_links_and_protected_files_rejected(self):
        (self.root / "new file.md").symlink_to(self.root / "code.py")
        self.reject("goal 1")
        self.reject("diff")
        for name in ("test_x.py", ".env", "../outside.py", "/tmp/new.txt"):
            self.session.files[name] = "text"
            self.reject("diff " + name)

    def test_sensitive_values_and_absolute_paths_are_not_even_previewed(self):
        with patch.dict(os.environ, OPENAI_API_KEY="AUniqueKeyForExport"):
            for private in (
                "/Users/test/project",
                "path=/srv/data",
                r"C:\work\x.py",
                r"\\host\folder",
                "file:///tmp/test",
                "password = 'sample'",
                "AUniqueKeyForExport",
                "\033[2J",
                "see .env",
            ):
                with self.subTest(private=private):
                    self.session.files["code.py"] = private
                    self.reject("diff")
                    with self.store.db:
                        self.store.db.execute(
                            "UPDATE goal_steps SET text=? WHERE position=2", (private,)
                        )
                    self.reject("goal 1")

    def test_removed_secrets_are_also_blocked(self):
        previous = "password = 'removed'\n"
        (self.root / "code.py").write_text(previous)
        self.session.base["code.py"] = previous
        self.reject("diff")

    def test_changed_plan_or_proposal_cannot_use_stale_approval(self):
        def change(_):
            self.session.files["code.py"] = "changed"
            return True

        with self.assertRaises(ValueError):
            export.command(self.session, "diff", change)
        with self.assertRaises(ValueError):
            export.command(
                self.session, "goal 1", lambda _: goals.cancel(self.store, 1) or True
            )
        self.assertFalse(self.files())

    def test_exclusion_during_confirmation_stops_export(self):
        def exclude(_):
            (self.root / ".continuumignore").write_text("code.py")
            return True

        with self.assertRaises(ValueError):
            export.command(self.session, "diff", exclude)
        self.assertFalse(self.files())

    def test_markdown_cannot_escape_code_fence(self):
        goals.create(
            self.store,
            "New goal",
            [goals.Step("~~~~~"), goals.Step("![image](https://example.org)")],
        )
        text = self.save("goal 2")
        self.assertIn("\n~~~~~~text\n", text)
        self.assertTrue(text.endswith("\n~~~~~~\n"))

    def test_failed_write_does_not_leave_partial_markdown(self):
        with (
            patch.object(os, "fsync", side_effect=OSError("disk full")),
            self.assertRaises(ValueError),
        ):
            export.command(self.session, "goal 1", lambda _: True)
        self.assertFalse(self.files())
