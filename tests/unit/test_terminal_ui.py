import io
import os
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.terminal.terminal_ui import (
    HIGHLIGHTS,
    LOGO,
    SMALL_LOGO,
    VERSION,
    Terminal,
    fit,
)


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

    def test_letter_fits_above_choices_and_never_splits_a_highlight(self):
        for width, height in [(254, 66), (80, 24), (46, 22), (60, 14), (30, 12)]:
            with (
                self.subTest(size=(width, height)),
                patch(
                    "shutil.get_terminal_size",
                    return_value=os.terminal_size((width, height)),
                ),
                redirect_stdout(io.StringIO()) as output,
            ):
                count = Terminal().picker(Path("demo"), Path("recent"))
                text = output.getvalue()
                lines = text.splitlines()
                self.assertEqual(count, len(lines))
                self.assertLess(count, height)
                self.assertLess(max(map(len, lines)), width)
                self.assertIn("recent", text)
                self.assertIn("[q]", text)
                self.assertNotIn("\033", text)
                if height >= 22:
                    self.assertIn(f"What's new in {VERSION}", text)
                    self.assertIn("Hello there,", text)
                    self.assertLess(
                        text.index("The PatchDawn team"), text.index("[Enter]")
                    )
                    body = " ".join(text.replace("│", "").split())
                    self.assertIn(HIGHLIGHTS[0], body)
                    if width >= 80:
                        for item in HIGHLIGHTS:
                            self.assertIn(item, body)
                else:
                    self.assertIn("New · C for chat", text)
                    self.assertNotIn("╭", text)

    def test_letter_reserves_feedback_and_prompt_rows(self):
        ui = Terminal()
        ui.color = False
        self.assertEqual(ui.release_letter(0), [])
        for width in (28, 38, 54, 72, 120):
            ui.width = ui.columns = width
            for room in range(1, 20):
                rows = ui.release_letter(room)
                self.assertLessEqual(len(rows), room)
                self.assertLessEqual(max(map(len, rows)), width)
                if "╭" in rows[0]:
                    self.assertIn("╯", rows[-1] or rows[-2])
                    self.assertIn("The PatchDawn team", "".join(rows))

    def test_patchdawn_headers(self):
        from continuum_code.terminal.sky_ui import header

        model = SimpleNamespace(provider="demo")
        for logo in (LOGO, SMALL_LOGO):
            self.assertEqual(len(set(map(len, logo))), 1)
        for width, height in [(160, 40), (120, 24), (80, 24), (40, 16), (30, 10)]:
            for ascii_only in (False, True):
                with self.subTest(width=width, ascii=ascii_only):
                    text, _ = header(width, height, model, 25, "256", ascii_only)
                    self.assertIn("PatchDawn", text)
                    self.assertNotIn("ontinuum", text)
                    if ascii_only:
                        self.assertTrue(text.isascii())

    def test_layouts(self):
        for width, height, title in [
            (126, 66, LOGO[0]),
            (80, 24, LOGO[0]),
            (45, 22, SMALL_LOGO[0]),
            (32, 20, "∞ PATCHDAWN"),
            (80, 12, "∞ PATCHDAWN"),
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
                    "1 text file",
                    "/help",
                    "◇ plan",
                ]:
                    self.assertIn(value, text)

    def test_no_color(self):
        text = self.render(80, 24, "1")
        self.assertNotIn("\033", text)
        self.assertIn("─", text)
        self.assertIn("1 text file", text)

    def test_folder_name_stays_on_one_line(self):
        self.assertEqual(fit("a\nb\033", 4), "a b ")
        self.assertEqual(fit("界界界", 4), "界…")


class InteractiveWelcomeTests(unittest.TestCase):
    def test_infinity_fits_and_rotates(self):
        from continuum_code.terminal.console_view import infinity

        for height in (4, 7, 12):
            front = infinity(height, 0)
            edge = infinity(height, 9)
            self.assertEqual(len(front), height)
            self.assertTrue(all(len(line) == height * 4 for line in front))
            self.assertLess(
                sum(len(line.strip()) for line in edge),
                sum(len(line.strip()) for line in front),
            )
            # Two open lobes and a solid crossover.
            self.assertEqual(len(front[height // 2].split()), 3)
            self.assertTrue(
                all(
                    c != " "
                    for c in front[height // 2][2 * height - 1 : 2 * height + 1]
                )
            )

    def test_brand_in_empty_terminal_only(self):
        from continuum_code.core.app import COMMANDS
        from continuum_code.terminal import console_view as view

        for columns, lines in ((126, 66), (80, 24), (48, 17), (35, 12)):
            with self.subTest(size=(columns, lines)):
                out = io.StringIO()
                with patch.dict(
                    os.environ,
                    TERM="xterm-256color",
                    NO_COLOR="",
                    CONTINUUM_REDUCE_MOTION="1",
                ):
                    ui = view.Composer(
                        {**view.DEFAULTS, "color": "256", "theme": "Original"}
                    )
                session = SimpleNamespace(
                    root=Path("sample"),
                    model="demo",
                    mode="isolated",
                    history=[],
                    store=SimpleNamespace(
                        id=None, latest_id=lambda: 1, unfinished=lambda: True
                    ),
                )
                ui.session, ui.percent, ui.commands = session, 0, COMMANDS
                with (
                    patch.object(view, "_active", ui),
                    patch(
                        "shutil.get_terminal_size",
                        return_value=os.terminal_size((columns, lines)),
                    ),
                    patch.dict(
                        os.environ,
                        CONTINUUM_REDUCE_MOTION="1",
                        TERM="xterm-256color",
                        NO_COLOR="",
                    ),
                    redirect_stdout(out),
                    patch.object(out, "isatty", return_value=True),
                ):
                    view.welcome(session, COMMANDS)
                    ui.draw()
                    text = out.getvalue()
                    if lines == 66:
                        self.assertIn(LOGO[0], text)
                        self.assertIn("/tasks", text)
                    self.assertIn("Permissions · ", text)
                    self.assertIn("Type a message", text)
                    if lines >= 17:
                        self.assertIn("\033[38;5;141m", text)
                        top, left, height, frame = ui.mark
                        self.assertGreater(top, ui.header)
                        self.assertLess(top + height, ui.bottom + 1)
                        self.assertLessEqual(abs(left * 2 + 4 * height - columns), 2)
                        self.assertEqual(frame, 0)
                        self.assertEqual(ui.watermark(True), "")
                    else:
                        self.assertIsNone(ui.mark)
                    ui.text = "/"
                    ui.draw()
                    self.assertIsNone(ui.mark)
                    ui.text = ""
                    session.history.append({"role": "user", "content": "hello"})
                    ui.draw()
                    self.assertIsNone(ui.mark)

    def test_english_confirmation_defaults_to_no(self):
        from continuum_code.core.app import yes

        for value, allowed in [
            ("Y", True),
            ("yes", True),
            ("sí", True),
            ("", False),
            ("N", False),
            ("maybe", False),
        ]:
            with patch("builtins.input", return_value=value) as ask:
                self.assertEqual(yes("Apply?"), allowed)
                ask.assert_called_once_with("Apply? [y/N] ")
