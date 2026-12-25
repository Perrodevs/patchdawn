"""Startup menus follow the window size while they wait for an answer."""

import codecs
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import tempfile
import termios
import time
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from continuum_code.terminal import console_view as view

ROOT = Path(__file__).resolve().parents[2]
SEQUENCE = re.compile(r"\x1b\[[?0-9;]*[A-Za-z]|\x1b[^\[]|[^\x1b]", re.DOTALL)
SMALL, LARGE = (126, 35), (254, 66)


class Screen:
    """Enough of a terminal to read the text and find the cursor."""

    def __init__(self, size):
        self.width, self.height = size
        self.rows = [[" "] * self.width for _ in range(self.height)]
        self.y = self.x = self.clears = 0
        self.rest = ""

    def resize(self, size):
        """Keep the old cells, as a real window does until the program redraws."""
        width, height = size
        rows = [(row + [" "] * width)[:width] for row in self.rows[-height:]]
        rows += [[" "] * width for _ in range(height - len(rows))]
        self.y = min(self.y, height - 1)
        self.x = min(self.x, width - 1)
        self.width, self.height, self.rows = width, height, rows

    def feed(self, text):
        self.rest += text
        end = 0
        while match := SEQUENCE.match(self.rest, end):
            end = match.end()
            self.token(match[0])
        self.rest = self.rest[end:]

    def token(self, t):
        if t[0] == "\x1b":
            if t[1] != "[" or t[2] == "?":
                return
            values = [int(v or 0) for v in t[2:-1].split(";")]
            count = max(1, values[0])
            if t[-1] == "H":
                self.y = count - 1
                self.x = (max(1, values[1]) if len(values) > 1 else 1) - 1
            elif t[-1] == "C":
                self.x = min(self.width - 1, self.x + count)
            elif t[-1] == "D":
                self.x = max(0, self.x - count)
            elif t[-1] in "JK":
                whole = values[0] == 2
                self.clears += whole and t[-1] == "J"
                start = 0 if whole else self.x
                self.rows[self.y][start:] = [" "] * (self.width - start)
                if t[-1] == "J":
                    for y in range(0 if whole else self.y + 1, self.height):
                        self.rows[y] = [" "] * self.width
        elif t == "\n":
            self.y += 1
            if self.y == self.height:
                self.y -= 1
                self.rows = [*self.rows[1:], [" "] * self.width]
        elif t == "\r":
            self.x = 0
        elif t == "\b":
            self.x = max(0, self.x - 1)
        elif t.isprintable():
            self.rows[self.y][min(self.x, self.width - 1)] = t
            self.x += 2 if unicodedata.east_asian_width(t) in "WF" else 1

    def text(self):
        return "\n".join("".join(row).rstrip() for row in self.rows).rstrip()


class StartMenus(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = base / "home"
        self.project = base / ("project-" + "ñ" * 60)
        self.home.mkdir()
        self.project.mkdir()
        (self.project / "a.py").write_text("x = 1\n")

    def open(self, size, **env):
        screen = Screen(size)
        values = {
            k: v
            for k, v in os.environ.items()
            if k not in ("NO_COLOR", "CONTINUUM_SIMPLE", "CONTINUUM_HOME")
        }
        values.update(
            HOME=str(self.home),
            TERM="xterm-256color",
            LANG="en_US.UTF-8",
            CONTINUUM_OFFLINE="1",
            PYTHONDONTWRITEBYTECODE="1",
            **env,
        )
        pid, fd = pty.fork()
        if not pid:
            try:
                os.chdir(self.project)
                time.sleep(0.2)
                script = str(ROOT / "continuum.py")
                os.execve(sys.executable, [sys.executable, "-B", script], values)
            finally:
                os._exit(127)
        screen.pid, screen.fd, screen.raw = pid, fd, b""
        screen.decoder = codecs.getincrementaldecoder("utf8")("replace")
        self.window(screen, size)
        self.addCleanup(self.close, screen)
        return screen

    def close(self, screen):
        for action in (
            lambda: os.kill(screen.pid, signal.SIGKILL),
            lambda: os.waitpid(screen.pid, 0),
            lambda: os.close(screen.fd),
        ):
            try:
                action()
            except (OSError, ChildProcessError):
                pass

    def window(self, screen, size):
        width, height = size
        screen.resize(size)
        fcntl.ioctl(
            screen.fd, termios.TIOCSWINSZ, struct.pack("HHHH", height, width, 0, 0)
        )

    def settle(self, screen, want, quiet=0.3):
        """Read until the text is there and the program stops writing."""
        limit = time.monotonic() + 15
        while time.monotonic() < limit:
            if select.select([screen.fd], [], [], quiet)[0]:
                try:
                    data = os.read(screen.fd, 65536)
                except OSError:
                    break
                screen.raw += data
                screen.feed(screen.decoder.decode(data))
            elif want in screen.text():
                return screen.text()
        self.fail(f"Missing {want!r} in:\n{screen.text()}")

    def reach(self, prompt, size):
        screen = self.open(size)
        self.settle(screen, "Project ›")
        if prompt == "Mode ›":
            os.write(screen.fd, b"2\r")
            self.settle(screen, "Mode ›")
        return screen

    def test_letter_on_every_launch_without_an_extra_prompt(self):
        for _ in range(2):
            screen = self.reach("Project ›", SMALL)
            self.assertEqual(screen.text().count("What's new in"), 1)
            self.window(screen, (60, 14))
            self.assertIn("New · C for chat", self.settle(screen, "Project ›"))
            self.window(screen, LARGE)
            self.assertIn("The PatchDawn team", self.settle(screen, "Project ›"))
            os.write(screen.fd, b"2\r")
            self.assertNotIn("What's new in", self.settle(screen, "Mode ›"))

    def test_each_menu_matches_one_opened_at_the_final_size(self):
        for prompt in ("Project ›", "Mode ›"):
            with self.subTest(prompt=prompt):
                expected = {
                    size: self.settle(self.reach(prompt, size), prompt)
                    for size in (SMALL, LARGE, (60, 14))
                }
                screen = self.reach(prompt, SMALL)
                for size in (LARGE, SMALL, (60, 14), LARGE, SMALL):
                    self.window(screen, size)
                    text = self.settle(screen, prompt)
                    self.assertEqual(text.count(prompt), 1)
                    self.assertEqual(text, expected[size])

    def test_the_draft_and_cursor_survive_and_nothing_is_chosen(self):
        screen = self.reach("Mode ›", SMALL)
        os.write(screen.fd, "plño".encode() + b"\x1b[D\x1b[D")
        self.settle(screen, "Mode › plño")
        column, clears = screen.x, screen.clears
        for size in (LARGE, SMALL, LARGE):
            self.window(screen, size)
            text = self.settle(screen, "Mode › plño")
            self.assertEqual(screen.x, column)
            self.assertTrue(text.endswith("Mode › plño"))
            self.assertEqual(text.splitlines()[screen.y].strip(), "Mode › plño")
        # One write replaces the screen. Clearing it first would flash.
        self.assertEqual(screen.clears, clears)
        os.write(screen.fd, b"\x7f\r")
        self.settle(screen, "Choose 1, 2 or 3.")

    def test_a_wrong_answer_leaves_one_menu_and_control_c_exits(self):
        screen = self.reach("Project ›", SMALL)
        os.write(screen.fd, b"zzz\r")
        text = self.settle(screen, "Press F to choose a folder.")
        self.assertEqual(text.count("Project ›"), 1)
        self.window(screen, LARGE)
        self.settle(screen, "Press F to choose a folder.")
        os.write(screen.fd, b"\x03")
        limit = time.monotonic() + 10
        while (done := os.waitpid(screen.pid, os.WNOHANG))[0] == 0:
            self.assertLess(time.monotonic(), limit)
            if select.select([screen.fd], [], [], 0.05)[0]:
                try:
                    screen.raw += os.read(screen.fd, 65536)
                except OSError:
                    pass
        self.assertEqual(os.waitstatus_to_exitcode(done[1]), 0)
        self.assertIn(b"\x1b[?1049l", screen.raw)

    def test_the_menu_follows_the_window_while_finder_is_open(self):
        size = [os.terminal_size(SMALL)]
        drawn = []
        with (
            patch.object(view, "_active", Mock()),
            patch.object(view.shutil, "get_terminal_size", side_effect=lambda: size[0]),
            patch.object(view, "frame"),
        ):
            menu = view.StartMenu(lambda: drawn.append(size[0]), "Project › ")
            menu.paint()
            with menu.waiting():
                size[0] = os.terminal_size(LARGE)
                limit = time.monotonic() + 5
                while len(drawn) < 2 and time.monotonic() < limit:
                    time.sleep(0.01)
            size[0] = os.terminal_size(SMALL)
            time.sleep(0.12)
        self.assertEqual(drawn, [SMALL, LARGE])

    def test_line_mode_keeps_one_prompt(self):
        screen = self.open(SMALL, NO_COLOR="1")
        self.settle(screen, "Project ›")
        self.window(screen, LARGE)
        time.sleep(0.2)
        os.write(screen.fd, b"2\r")
        text = self.settle(screen, "Mode ›")
        self.assertEqual(text.count("Project ›"), 1)
        self.assertNotIn(b"\x1b[?1049h", screen.raw)

    def test_screen_reader_text_has_no_drawings_or_redraws(self):
        folder = self.home / ".local/share/continuum-code"
        folder.mkdir(parents=True, mode=0o700)
        (folder / "settings.json").write_text('{"version":10,"values":{"reader":"on"}}')
        screen = self.open(SMALL)
        self.settle(screen, "Project:")
        for line, answer in (
            ("zz", "Press F to choose"),
            ("2", "Mode:"),
            ("", "Message:"),
            ("/status", "the AI proposes and you decide"),
            ("/nothing-like-this", "No matching command"),
        ):
            os.write(screen.fd, line.encode() + b"\r")
            self.settle(screen, answer)
        # Readline may still announce that it accepts a paste.
        plain = re.sub(rb"\x1b\[\?(2004|1034)[hl]", b"", screen.raw)
        self.assertNotIn(b"\x1b", plain)
        for mark in "█─│╭∞◇✓×▪❯":
            self.assertNotIn(mark, screen.raw.decode())
        self.assertEqual(screen.raw.count(b"New in "), 1)


if __name__ == "__main__":
    unittest.main()
