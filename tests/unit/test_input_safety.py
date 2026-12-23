"""Early keystrokes never answer an approval and pasted lines stay intact."""

import os
import pty
import select
import shutil
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from continuum_code.terminal import console_view as view
from continuum_code.terminal.preferences import DEFAULTS

ROOT = Path(__file__).resolve().parents[2]
CHILD = """
import sys, time
from pathlib import Path
from types import SimpleNamespace
from continuum_code.terminal.preferences import DEFAULTS
from continuum_code.terminal import console_view as view
if sys.argv[1] == "full":
    ui = view.Composer({**DEFAULTS, "ambient": False})
    ui.compact = True
    ui.session = SimpleNamespace(
        root=Path("/x"), mode="isolated", mode_label="Isolated", model="m", history=[]
    )
    ui.percent = 0
    ui.resize()
    view._active = ui
    ui.paste = True
print("READY", flush=True)
time.sleep(0.5)
answer = view.approval("Apply? [y/N] ")
print("ANSWER=" + repr(answer), "PASTE=" + str(view._active and view._active.paste), flush=True)
"""


class ApprovalTests(unittest.TestCase):
    def answer(self, mode, early, later):
        """Send one text before the question exists and another after it shows."""
        with tempfile.TemporaryDirectory() as home:
            pid, fd = pty.fork()
            if not pid:
                try:
                    os.chdir(ROOT)
                    os.execve(
                        sys.executable,
                        [sys.executable, "-B", "-c", CHILD, mode],
                        {**os.environ, "HOME": home, "TERM": "xterm-256color"},
                    )
                finally:
                    os._exit(127)
            out = b""
            steps = [(b"READY", early), (b"[y/N]", later)]
            deadline = time.monotonic() + 15
            try:
                while time.monotonic() < deadline and b"PASTE=" not in out:
                    if select.select([fd], [], [], 0.1)[0]:
                        try:
                            data = os.read(fd, 65536)
                        except OSError:
                            break
                        if not data:
                            break
                        out += data
                    if steps and steps[0][0] in out:
                        os.write(fd, steps.pop(0)[1])
            finally:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
                os.close(fd)
        return out.decode(errors="replace")

    def test_early_yes_never_approves(self):
        for mode in ("full", "lines"):
            for early in (b"y\r", b"\033[200~y\r", b"y"):
                with self.subTest(mode=mode, early=early):
                    out = self.answer(mode, early, b"n\r")
                    self.assertIn("ANSWER='n'", out)

    def test_answer_after_the_question_still_works(self):
        for mode in ("full", "lines"):
            with self.subTest(mode=mode):
                self.assertIn("ANSWER='y'", self.answer(mode, b"", b"y\r"))

    def test_discarding_a_paste_never_leaves_the_composer_stuck(self):
        self.assertIn("PASTE=False", self.answer("full", b"x\033[201~", b"n\r"))


class PasteTests(unittest.TestCase):
    def paste(self, text, ui=None):
        ui = ui or view.Composer({**DEFAULTS, "ambient": False})
        ui.commands = {"/exit": "leave"}
        for k in ("\033[200~", *text, "\033[201~"):
            self.assertFalse(ui.edit(k))
        return ui

    def send(self, text):
        """Return the line that prompt() gives to the chat."""
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        os.write(w, text.encode() + b"\r")
        ui = view.Composer({**DEFAULTS, "ambient": False})
        keys = MagicMock()
        keys.return_value.__enter__.return_value = r
        with patch.object(view, "keys", keys), patch.object(view, "frame"):
            return ui.prompt(
                MagicMock(history=[], root=Path("/x"), mode_label="Isolated"),
                0,
                {},
                None,
            )

    def test_lines_tabs_and_indentation_survive(self):
        code = "def f():\n\tif x:\n\n\t\treturn 1"
        self.assertEqual(self.paste(code).text, code)
        self.assertEqual(self.paste("a\rb").text, "a\nb")
        self.assertEqual(self.send(f"\033[200~{code}\033[201~"), code)

    def test_first_line_keeps_its_indentation(self):
        code = "    a = 1\n    b = 2"
        self.assertEqual(self.send(f"\033[200~\n{code}\n\n\033[201~"), code)
        self.assertEqual(self.send("  hello  "), "hello")

    def test_pasted_command_stays_on_one_line(self):
        self.assertEqual(self.send("\033[200~/goal new\nx\033[201~"), "/goal new x")
        self.assertEqual(self.send("\033[200~hello\n/exit\033[201~"), "hello\n/exit")

    def test_draft_draws_on_one_row(self):
        for ascii_only in (False, True):
            ui = view.Composer({**DEFAULTS, "ambient": False, "ascii": ascii_only})
            self.paste("one\n\ttwo", ui)
            ui.compact = True
            ui.session = MagicMock(root=Path("/x"), mode_label="Isolated")
            ui.percent = 0
            frames = []
            size = os.terminal_size((60, 20))
            with (
                patch.object(shutil, "get_terminal_size", return_value=size),
                patch.object(view, "frame", frames.append),
            ):
                ui.draw()
            mark = "|" if ascii_only else "↵"
            self.assertIn(f"one{mark} two", frames[-1])
            self.assertNotIn("\n", frames[-1])
            self.assertEqual(ui.cursor, 3 + len("one| two"))

    def test_text_over_the_limit_is_reported(self):
        ui = self.paste("x" * 32010)
        self.assertEqual((len(ui.text), ui.dropped), (32000, 10))
        ui.compact = True
        ui.session = MagicMock(root=Path("/x"), mode_label="Isolated")
        ui.percent = 0
        frames = []
        size = os.terminal_size((80, 20))
        with (
            patch.object(shutil, "get_terminal_size", return_value=size),
            patch.object(view, "frame", frames.append),
        ):
            ui.draw()
        self.assertIn("10 characters left out", frames[-1])
        ui.edit("\x15")
        self.assertEqual((ui.text, ui.dropped), ("", 0))


if __name__ == "__main__":
    unittest.main()
