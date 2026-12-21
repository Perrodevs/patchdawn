import io
import os
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from terminal_ui import LOGO, SMALL_LOGO, Terminal, fit


class WelcomeTests(unittest.TestCase):
    def render(self, columns, rows, no_color=""):
        session = SimpleNamespace(
            root=Path("Mi proyecto"), files={"a.py": "value"}, model="qwen/local"
        )
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(output, "isatty", return_value=True),
            patch.dict(os.environ, TERM="xterm-256color", NO_COLOR=no_color),
            patch(
                "shutil.get_terminal_size",
                return_value=os.terminal_size((columns, rows)),
            ),
            patch("builtins.input", return_value="/help") as prompt,
        ):
            ui = Terminal()
            ui.picker(Path("/parent") / ("long" * 50))
            ui.welcome(session)
            self.assertEqual(ui.prompt("plan"), "/help")
            prompt.assert_called_once_with("  ❯ ")
        return output.getvalue()

    def test_layouts(self):
        for width, height, title in [
            (126, 66, LOGO[0]),
            (80, 24, LOGO[0]),
            (45, 22, SMALL_LOGO[0]),
            (32, 20, "∞ CONTINUUM"),
            (80, 12, "∞ CONTINUUM"),
        ]:
            with self.subTest(width=width, height=height):
                text = self.render(width, height)
                self.assertIn("\033[38;5;", text)
                lines = re.sub(r"\033\[[0-9;]*m", "", text).splitlines()
                self.assertLess(max(map(len, lines)), width)
                for value in [
                    title,
                    "Mi proyecto",
                    "qwen/local",
                    "1 archivo",
                    "/help",
                    "◇ plan",
                ]:
                    self.assertIn(value, text)

    def test_no_color(self):
        text = self.render(80, 24, "1")
        self.assertNotIn("\033", text)
        self.assertIn("─", text)
        self.assertIn("1 archivo de texto", text)

    def test_folder_name_stays_on_one_line(self):
        self.assertEqual(fit("a\nb\033", 4), "a b ")
        self.assertEqual(fit("界界界", 4), "界…")
