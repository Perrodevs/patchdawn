"""Commands of the user that run after a change is applied."""

import io
import os
import sys
import tempfile
import unittest
import venv
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session

FORMAT = """import os, pathlib, sys
for name in sys.argv[1:]:
    path = pathlib.Path(name)
    path.write_text(path.read_text().replace("=2", " = 2"))
pathlib.Path("extra.txt").write_text("not mine")
"""


@unittest.skipUnless(sys.platform == "darwin", "macOS isolation")
class HookTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = base / "project"
        self.root.mkdir()
        self.file = self.root / "app.py"
        self.file.write_text("x=1\n")
        (self.root / "tidy.py").write_text(FORMAT)
        venv.create(self.root / ".venv", symlinks=True)
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.session = Session(self.root)
        self.addCleanup(self.session.store.db.close)

    def run_command(self, text, *answers):
        out = io.StringIO()
        with patch("builtins.input", side_effect=[*answers]), redirect_stdout(out):
            self.session.command(text)
        return out.getvalue()

    def propose(self, text="x=2\n"):
        self.session.files = {**self.session.files, "app.py": text}

    def test_the_result_is_a_diff_that_the_user_approves(self):
        out = self.run_command("/hook add python3 tidy.py {files}", "y")
        self.assertIn("tidy.py", out)
        self.assertIn("Hook added", out)
        self.propose()
        out = self.run_command("/apply", "y", "y")
        self.assertIn("+x = 2", out)
        self.assertEqual(self.file.read_text(), "x = 2\n")
        self.assertFalse((self.root / "extra.txt").exists())
        self.assertFalse(self.session.pending())
        self.run_command("/undo app.py", "y")
        self.assertEqual(self.file.read_text(), "x=2\n")
        self.run_command("/undo app.py", "y")
        self.assertEqual(self.file.read_text(), "x=1\n")

    def test_refusing_keeps_the_applied_change(self):
        self.run_command("/hook add python3 tidy.py {files}", "y")
        self.propose()
        self.run_command("/apply", "y", "n")
        self.assertEqual(self.file.read_text(), "x=2\n")

    def test_failures_and_changed_commands_never_undo_the_apply(self):
        (self.root / "tidy.py").write_text("raise SystemExit('broken')\n")
        self.run_command("/hook add python3 tidy.py {files}", "y")
        self.propose()
        out = self.run_command("/apply", "y")
        self.assertIn("Exit status 1", out)
        self.assertEqual(self.file.read_text(), "x=2\n")

    def test_a_folder_replaced_with_a_link_is_not_read(self):
        (self.root / "sub").mkdir()
        (self.root / "sub/mod.py").write_text("y = 1\n")
        (self.root / "tidy.py").write_text(
            "import os, shutil\nshutil.rmtree('sub')\nos.mkdir('../other')\n"
            "open('../other/mod.py', 'w').write('planted')\n"
            "os.symlink('../other', 'sub')\n"
        )
        self.run_command("/hook add python3 tidy.py {files}", "y")
        self.session.files = self.session.scan_project()
        self.session.base = dict(self.session.files)
        self.session.files["sub/mod.py"] = "y = 2\n"
        self.run_command("/apply", "y")
        self.assertEqual((self.root / "sub/mod.py").read_text(), "y = 2\n")

    def test_off_remove_and_refused(self):
        out = self.run_command("/hook add python3 tidy.py {files}", "n")
        self.assertIn("Nothing ran", out)
        self.run_command("/hook add python3 tidy.py {files}", "y")
        self.run_command("/hook off 1")
        self.propose()
        self.run_command("/apply", "y")
        self.assertEqual(self.file.read_text(), "x=2\n")
        self.run_command("/hook remove 1")
        self.assertIn("No hooks", self.run_command("/hook"))
        for text in ("add npm install", "add {files}", "on 9", "what"):
            with self.subTest(text), self.assertRaises(ValueError):
                self.run_command("/hook " + text)


if __name__ == "__main__":
    unittest.main()
