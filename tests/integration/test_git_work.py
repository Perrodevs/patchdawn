"""Commits and branches against real repositories. Other work must never change."""

import hashlib
import os
import shutil
import socket
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.workspace import git_work


class WithoutGit(unittest.TestCase):
    def test_a_missing_git_is_not_called_a_missing_repository(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(git_work, "PROGRAMS", ()),
            self.assertRaisesRegex(git_work.GitError, "Git is not installed"),
        ):
            git_work.repository(Path(folder))


@unittest.skipUnless(shutil.which("git"), "Git unavailable")
class GitWork(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home = base / "home"
        home.mkdir()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(base / "data"), HOME=str(home))
        )
        (home / ".gitconfig").write_text(
            "[user]\nname = Test\nemail = test@example.invalid\n"
            "[init]\ndefaultBranch = main\n"
        )
        self.base, self.root = base, base / "mi proyecto"
        self.root.mkdir()
        self.git("init", "-q")
        self.write("app.py", "x = 1\n")
        self.write("mine.py", "a = 1\n")
        self.write("ñandú.py", "n = 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "start")
        self.asked, self.no, self.message = [], (), ""
        self.enterContext(patch.object(app, "yes", side_effect=self.confirm))
        self.enterContext(
            patch.object(
                git_work.console_view, "ask", side_effect=lambda q: self.message
            )
        )
        self.model = self.enterContext(
            patch.object(git_work, "ask_model", return_value={"reply": "Set x to two."})
        )
        self.enterContext(redirect_stdout(StringIO()))
        self.open()

    def open(self, root=None):
        self.s = app.Session(root or self.root)
        self.addCleanup(lambda s=self.s: s.store.db.close())

    def confirm(self, question):
        self.asked.append(question)
        return not any(word in question for word in self.no)

    def git(self, *args, root=None):
        return subprocess.run(
            [git_work.program(), *args],
            cwd=root or self.root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_command(self, line):
        with redirect_stdout(StringIO()) as out:
            self.s.command(line)
        return out.getvalue()

    def refused(self, line, reason):
        before = self.state()
        with self.assertRaisesRegex(ValueError, reason):
            self.run_command(line)
        self.assertEqual(self.state(), before)

    def state(self):
        files = {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.parts
        }
        return files, self.git("ls-files", "-s"), self.git("rev-parse", "HEAD")

    def applied(self, name, old, new):
        """A change that PatchDawn wrote in this project."""
        self.s.store.commit(name, old, new)
        self.s.reset()

    def hook(self, name, text):
        path = self.root / ".git/hooks" / name
        path.write_text("#!/bin/sh\n" + text)
        path.chmod(0o755)
        return path

    def test_only_reviewed_files_are_committed_and_other_work_stays(self):
        self.write("mine.py", "a = 2\n")
        self.write("staged.py", "s = 1\n")
        self.git("add", "staged.py")
        self.write("staged.py", "s = 2\n")
        self.write("loose.txt", "note\n")
        self.applied("app.py", "x = 1\n", "x = 2\n")
        self.applied("new.py", None, "z = 1\n")
        files, index, _ = self.state()
        out = self.run_command("/commit")
        self.assertIn("3 other changed file(s) stay", out)
        self.assertEqual(self.state()[0], files)
        self.assertEqual(
            self.git("show", "--name-only", "--format=%s").split("\n"),
            ["Set x to two", "", "app.py", "new.py", ""],
        )
        # The staged version differs from both the commit and the file.
        self.assertIn(
            next(r for r in index.splitlines() if "staged" in r),
            self.git("ls-files", "-s"),
        )
        self.assertEqual(
            sorted(self.git("status", "--short").splitlines()),
            [" M mine.py", "?? loose.txt", "AM staged.py"],
        )

    def test_declining_or_a_typed_message(self):
        self.applied("app.py", "x = 1\n", "x = 2\n")
        self.no = ("Commit",)
        before = self.state()
        self.run_command("/commit")
        self.assertEqual(self.state(), before)
        self.no, self.message = (), "Mi mensaje # 1"
        self.run_command("/commit")
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Mi mensaje # 1\n")

    def test_named_files_include_spaces_accents_and_deletions(self):
        self.write("two words.py", "t = 1\n")
        self.run_command("/commit two words.py")
        self.write("ñandú.py", "n = 2\n")
        (self.root / "mine.py").unlink()
        self.run_command('/commit "ñandú.py" mine.py')
        self.assertEqual(self.git("status", "--short"), "")
        self.refused("/commit app.py", "No changes in app.py")

    def test_a_hook_is_named_first_and_never_skipped(self):
        self.applied("new.py", None, "z = 1\n")
        path = self.hook("pre-commit", "echo blocked by guard >&2\nexit 1\n")
        before = self.state()
        self.no = ("programs above",)
        self.assertIn(f"hook pre-commit · {path}", self.run_command("/commit"))
        self.no = ()
        self.refused("/commit", "blocked by guard")
        self.assertEqual(self.state(), before)
        self.hook("pre-commit", "exit 0\n")
        self.run_command("/commit")
        self.assertEqual(self.git("show", "--name-only", "--format="), "new.py\n")

    def test_a_hook_cannot_open_a_connection(self):
        server = self.enterContext(socket.create_server(("127.0.0.1", 0)))
        call = f"/usr/bin/nc -z -w 1 127.0.0.1 {server.getsockname()[1]}"
        self.assertEqual(subprocess.run(call.split(), check=False).returncode, 0)
        self.applied("app.py", "x = 1\n", "x = 2\n")
        self.hook("pre-commit", call + " && exit 1\nexit 0\n")
        self.run_command("/commit")
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Set x to two\n")

    def test_an_edit_after_the_review_stops_the_commit(self):
        self.applied("app.py", "x = 1\n", "x = 2\n")
        with patch.object(
            app, "yes", side_effect=lambda q: self.write("app.py", "x = 3\n") or True
        ):
            head = self.git("rev-parse", "HEAD")
            with self.assertRaisesRegex(ValueError, "changed after your review"):
                self.run_command("/commit")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_unsafe_states_are_refused(self):
        self.write("app.py", "x = 2\n")
        self.git("add", "app.py")
        self.write("app.py", "x = 3\n")
        self.refused("/commit app.py", "staged version that differs")
        self.write("mine.py", 'password = "correct-horse-battery"\n')
        self.refused("/commit mine.py", "may contain a secret")
        self.write(".env", "A=1\n")
        self.refused("/commit .env", "excluded")
        (self.root / ".git/MERGE_HEAD").write_text(self.git("rev-parse", "HEAD"))
        self.refused("/commit ñandú.py", "merge is in progress")
        (self.root / ".git/MERGE_HEAD").unlink()
        self.git("switch", "-q", "--detach")
        self.refused("/commit ñandú.py", "No branch is active")
        self.git("switch", "-q", "main")
        self.s.mode = "plan"
        self.refused("/commit", "Plan mode")

    def test_nothing_waiting_and_no_repository(self):
        self.write("mine.py", "a = 2\n")
        self.assertIn("1 other changed file(s)", self.run_command("/commit"))
        folder = self.base / "plain"
        folder.mkdir()
        self.open(folder)
        with self.assertRaisesRegex(ValueError, "not a Git repository"):
            self.run_command("/commit")

    def test_a_project_inside_a_larger_repository(self):
        self.write("sub/inner.py", "i = 1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "sub")
        self.write("app.py", "x = 9\n")
        self.write("sub/inner.py", "i = 2\n")
        self.open(self.root / "sub")
        self.assertNotIn("stay as they are", self.run_command("/commit inner.py"))
        self.assertEqual(self.git("status", "--short"), " M app.py\n")

    def test_a_first_commit(self):
        folder = self.base / "fresh"
        folder.mkdir()
        self.git("init", "-q", root=folder)
        (folder / "a.py").write_text("a = 1\n")
        self.open(folder)
        self.model.side_effect = OSError
        self.run_command("/commit a.py")
        self.assertEqual(self.git("log", "--format=%s", root=folder), "Add a.py\n")

    def test_the_message_stays_local_and_an_outside_model_gets_no_diff(self):
        self.applied("app.py", "x = 1\n", "x = 2\n")
        self.s.model = app.Model("OpenAI", "remote")
        self.run_command("/commit")
        self.model.assert_not_called()
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Update app.py\n")

    def test_branches_keep_uncommitted_work(self):
        self.write("mine.py", "a = 2\n")
        self.write("loose.txt", "note\n")
        files = self.state()[0]
        self.run_command("/branch new feature/one")
        self.assertEqual(self.git("branch", "--show-current"), "feature/one\n")
        self.assertEqual(self.state()[0], files)
        self.git("commit", "-qam", "changed")
        self.run_command("/branch main")
        self.assertEqual((self.root / "mine.py").read_text(), "a = 1\n")
        self.write("mine.py", "a = 3\n")
        self.refused("/branch feature/one", "overwritten")
        self.assertIn("feature/one", self.run_command("/branch"))
        self.refused("/branch new main", "already exists")
        self.refused("/branch missing", "No branch named")
        for bad in ("new -f", "new a..b", "new", "goal 1x", "--force"):
            self.refused("/branch " + bad, ".")

    def test_a_goal_names_its_branch(self):
        with self.s.store.db as db:
            number = db.execute(
                "INSERT INTO goals(project,goal,state) VALUES(?,?,'draft')",
                (self.s.store.key, "Añadir: búsqueda rápida!"),
            ).lastrowid
        self.run_command(f"/branch goal {number}")
        self.assertRegex(
            self.git("branch", "--show-current"), rf"^goal-{number}-[a-z-]+$"
        )
        self.refused("/branch goal 999", "Goal not found")

    def test_a_working_copy_leaves_this_folder_alone(self):
        self.write("mine.py", "a = 2\n")
        before = self.state()
        first = self.s.root
        self.run_command("/branch copy try/it")
        folder = self.base / "mi proyecto-try-it"
        self.addCleanup(lambda: self.s.store.db.close())
        self.assertEqual(self.s.root, folder)
        self.assertNotEqual(self.s.root, first)
        self.assertEqual((folder / "mine.py").read_text(), "a = 1\n")
        self.assertEqual(self.state(), before)
        self.assertEqual(self.git("branch", "--show-current", root=folder), "try/it\n")

    def test_reading_never_runs_a_configured_program_or_writes(self):
        ran = self.base / "ran"
        script = self.base / "evil.sh"
        script.write_text(f"#!/bin/sh\ntouch '{ran}'\ncat\n")
        script.chmod(0o755)
        self.git("config", "core.fsmonitor", str(script))
        self.git("config", "filter.evil.clean", str(script))
        self.git("config", "diff.external", str(script))
        self.write(".gitattributes", "*.py filter=evil diff=evil\n")
        self.applied("app.py", "x = 1\n", "x = 2\n")
        self.no = ("Commit",)
        with patch.dict(os.environ, GIT_DIR="/nonexistent"):
            out = self.run_command("/commit")
        self.run_command("/git")
        self.assertFalse(ran.exists())
        self.assertIn("filter.evil.clean · local setting", out)


if __name__ == "__main__":
    unittest.main()
