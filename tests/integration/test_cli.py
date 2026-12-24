import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app as c
from install import build


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        self.p = self.root / "a.py"
        self.p.write_text("x=1")
        config = patch.dict("os.environ", CONTINUUM_HOME=str(self.root / ".settings"))
        config.start()
        self.addCleanup(config.stop)
        self.s = c.Session(self.root)
        self.addCleanup(lambda: self.s.store.db.close())

    def test_conflict(self):
        self.s.files["a.py"] = "x=2"
        self.p.write_text("manual")
        with self.assertRaises(ValueError):
            self.s.apply()
        self.assertEqual(self.p.read_text(), "manual")

    def test_picker_retry_and_spaces(self):
        folder = self.root / "Mi proyecto con acentos á"
        folder.mkdir()
        (folder / "main.py").write_text("x = 2")
        # First cancel, then choose a folder with spaces.
        results = [
            subprocess.CompletedProcess([], 0, stdout=b"\n"),
            subprocess.CompletedProcess([], 0, stdout=f"{folder}/\n".encode()),
        ]
        with (
            patch("pathlib.Path.cwd", return_value=Path.home()),
            patch("continuum_code.core.desktop.MAC", True),
            patch("builtins.input", side_effect=["", ""]),
            patch("subprocess.run", side_effect=results),
        ):
            session = c.start_session()
        self.addCleanup(session.store.db.close)
        self.assertEqual(session.root, folder)
        self.assertEqual(session.files, {"main.py": "x = 2"})

    def test_picker_failure_can_exit(self):
        with (
            patch("continuum_code.core.desktop.MAC", True),
            patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess([], 1, stderr=b"unavailable"),
            ),
            patch("builtins.input", side_effect=["", "q"]),
        ):
            self.assertIsNone(c.start_session())

    def test_project_switch(self):
        folder = self.root / "Otro proyecto"
        folder.mkdir()
        self.s.mode = "direct"
        self.s.history.append({"role": "user", "content": "old"})
        self.s.undo.append(("a.py", "x=0", "x=1"))
        with patch.object(c, "choose_project", return_value=None):
            self.s.command("/project")
        self.assertEqual(self.s.root, self.root)
        self.assertTrue(self.s.history)
        with (
            patch.object(c, "choose_project", return_value=folder),
            patch("builtins.input", side_effect=["n", "s"]),
        ):
            self.s.command("/project")
            self.assertTrue(self.s.undo)
            self.assertEqual(self.s.root, self.root)
            self.s.command("/proyecto")
        self.assertEqual(self.s.root, folder)
        self.assertEqual(self.s.mode, "isolated")
        self.assertFalse(self.s.history or self.s.undo or self.s.files)

    def test_project_switch_protects_pending(self):
        self.s.files["a.py"] = "x=2"
        with patch.object(c, "choose_project") as picker, self.assertRaises(ValueError):
            self.s.command("/project")
        picker.assert_not_called()
        self.assertEqual(self.s.files["a.py"], "x=2")

    def test_exclusions(self):
        (self.root / "b.py").symlink_to(self.p)
        (self.root / ".env").write_text("private")
        self.assertEqual(list(c.snapshot(self.root)), ["a.py"])

    def test_sandbox(self):
        source = f"""import unittest,socket
class Restrictions(unittest.TestCase):
 def test_block(self):
    with self.assertRaises(OSError): open({str(self.p)!r},'rb')
    with self.assertRaises(OSError): open({str(self.p)!r},'wb')
    with self.assertRaises(PermissionError): socket.create_connection(('127.0.0.1',1234))
"""
        self.assertTrue(c.test({"test_block.py": source})[0])

    def test_direct(self):
        self.s.mode = "direct"
        with (
            patch.object(
                c,
                "propose",
                return_value={
                    "reply": "ok",
                    "file": "a.py",
                    "before": "1",
                    "after": "2",
                },
            ),
            patch("builtins.input", return_value="s") as consent,
        ):
            self.s.run("edit")
            consent.assert_called_once()
        self.assertEqual(self.p.read_text(), "x=2")
        with patch("builtins.input", return_value="s"):
            self.s.command("/undo")
        self.assertEqual(self.p.read_text(), "x=1")

    def test_interactive_only(self):
        exe = self.root / "continuum"
        build(exe)
        for args in [[], ["--json"], ["task"]]:
            self.assertEqual(
                subprocess.run([str(exe), *args], check=False, input=b"").returncode,
                2,
            )

    def test_retry_isolated(self):
        self.s.files["test_a.py"] = (
            "import unittest,a\nclass T(unittest.TestCase):\n def test_x(self):self.assertEqual(a.x,3)"
        )
        (self.root / "test_a.py").write_text(self.s.files["test_a.py"])
        self.s.reset()
        steps = [
            {"reply": "fix", "file": "a.py", "before": str(i), "after": str(i + 1)}
            for i in (1, 2)
        ]
        with (
            patch.object(c, "propose", side_effect=steps),
            patch("builtins.input", side_effect=["s", "n"]),
        ):
            self.s.run("corrige")
        self.assertEqual(self.s.files["a.py"], "x=3")
        self.assertEqual(self.p.read_text(), "x=1")
