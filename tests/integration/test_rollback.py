"""Go back to the earlier command, also when the new one cannot start."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import install
from continuum_code.core import previous

BROKEN = "raise RuntimeError('this version is broken')\n"


class Rollback(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "home"
        self.target = self.home / ".local/bin/patchdawn"
        self.saved = previous.place(self.target)
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(self.home),
                CONTINUUM_HOME=str(self.home / "data"),
                PATH=f"{self.target.parent}:/usr/bin:/bin",
            )
        )
        self.source = root / "source"
        for name in install.MODULES:
            copy = self.source / f"{name}.py"
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(install.SOURCE / f"{name}.py", copy)
        self.enterContext(patch.object(install, "SOURCE", self.source))
        self.ui = self.source / "continuum_code/terminal/terminal_ui.py"
        self.text = self.ui.read_text()

    def release(self, version, app=None):
        now = previous.re.search(r'^VERSION = "(.*)"$', self.text, 8)[1]
        self.ui.write_text(
            self.text.replace(f'VERSION = "{now}"', f'VERSION = "{version}"')
        )
        if app is not None:
            (self.source / "continuum_code/core/app.py").write_text(app)
        install.install(self.target)

    def run_command(self, *args):
        return subprocess.run(
            [str(self.target), *args],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )

    def test_only_the_last_different_version_is_kept(self):
        self.release("10.0.1")
        self.assertFalse(self.saved.exists())
        self.release("10.0.2")
        self.release("10.0.2")
        self.assertEqual(previous.version(self.saved), "10.0.1")
        self.release("10.0.3")
        self.assertEqual(previous.version(self.saved), "10.0.2")
        self.assertEqual(self.run_command("--version").stdout, "PatchDawn 10.0.3\n")
        install.install(self.target, remove=True)
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_another_build_of_the_same_version_keeps_the_older_one(self):
        self.release("10.0.1")
        self.release("10.0.2")
        first = self.target.read_bytes()
        app = self.source / "continuum_code/core/app.py"
        self.release("10.0.2", app=app.read_text() + "# another build\n")
        self.assertNotEqual(self.target.read_bytes(), first)
        self.assertEqual(previous.version(self.saved), "10.0.1")
        self.assertTrue(previous.rollback(self.target, lambda q: True))
        self.assertEqual(self.run_command("--version").stdout, "PatchDawn 10.0.1\n")

    def test_there_and_back(self):
        self.release("10.0.1")
        self.release("10.0.2")
        questions = []
        self.assertFalse(previous.rollback(self.target, lambda q: questions.append(q)))
        self.assertIn("from PatchDawn 10.0.2 back to 10.0.1", questions[0])
        self.assertEqual(previous.version(self.target), "10.0.2")
        for expected in ("10.0.1", "10.0.2"):
            self.assertTrue(previous.rollback(self.target, lambda q: True))
            out = self.run_command("--version").stdout
            self.assertEqual(out, f"PatchDawn {expected}\n")

    def test_a_broken_version_can_be_left_from_a_real_terminal(self):
        import pty

        self.release("10.0.1")
        self.release("10.0.2", app=BROKEN)
        self.assertIn("this version is broken", self.run_command().stderr)
        pid, fd = pty.fork()
        if pid == 0:
            os.execv(self.target, [str(self.target), "rollback"])
        os.write(fd, b"y\n")
        out = b""
        while True:
            try:
                data = os.read(fd, 4096)
            except OSError:
                data = b""
            if not data:
                break
            out += data
        os.close(fd)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 0, out)
        self.assertIn(b"Ready", out)
        self.assertNotIn("broken", self.run_command().stderr)
        self.assertEqual(self.run_command("--version").stdout, "PatchDawn 10.0.1\n")

    def test_a_script_cannot_go_back_and_strange_files_stay(self):
        self.release("10.0.1")
        self.assertEqual(self.run_command("rollback").returncode, 2)
        with self.assertRaisesRegex(ValueError, "No earlier version"):
            previous.rollback(self.target, lambda q: True)
        self.saved.write_text("mine")
        self.release("10.0.2")
        self.assertEqual(self.saved.read_text(), "mine")
        with self.assertRaises(ValueError):
            previous.rollback(self.target, lambda q: True)
        self.saved.unlink()
        self.saved.symlink_to(sys.executable)
        with self.assertRaises(ValueError):
            previous.rollback(self.target, lambda q: True)
        install.install(self.target, remove=True)
        self.assertTrue(self.saved.is_symlink())

    def test_a_failure_halfway_leaves_a_working_command(self):
        self.release("10.0.1")
        self.release("10.0.2")
        real, calls = os.replace, []

        def replace(a, b):
            calls.append(b)
            if len(calls) == 2:
                raise OSError("disk")
            real(a, b)

        with patch.object(os, "replace", replace), self.assertRaises(OSError):
            previous.rollback(self.target, lambda q: True)
        self.assertEqual(self.run_command("--version").stdout, "PatchDawn 10.0.1\n")


if __name__ == "__main__":
    unittest.main()
