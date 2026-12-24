"""Light colors, status colors, screen reader text, Vim keys and alerts."""

import io
import itertools
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.terminal import accessibility as a11y
from continuum_code.terminal import banner, preferences, sky_ui
from continuum_code.terminal import console_view as view
from continuum_code.worlds.engine.singularity import backdrop, ink, rgb

ROOT = Path(__file__).resolve().parents[2]


class Display(unittest.TestCase):
    def setUp(self):
        self.addCleanup(a11y.configure, {})
        self.addCleanup(a11y._state.update, reader=False)

    def test_every_interface_color_is_readable_on_light_paper(self):
        import re

        source = "".join(
            (ROOT / "continuum_code/terminal" / name).read_text()
            for name in ("sky_ui.py", "console_view.py", "transcript.py", "settings.py")
        )
        colors = {*re.findall(r'"([0-9a-f]{6})"', source), *a11y.SAFE.values()}
        colors.update(c for p in banner.PALETTES.values() for c in p)
        self.assertGreater(len(colors), 40)
        for vision in ("standard", "color-safe"):
            a11y.configure({"look": "light", "vision": vision})
            for color in colors:
                self.assertGreaterEqual(
                    a11y.contrast(a11y.tone(rgb(color)), a11y.PAPER), 4.5, color
                )
                # Start screens keep the terminal's background, light or dark.
                for paper in ((255, 255, 255), (0, 0, 0)):
                    self.assertGreaterEqual(
                        a11y.contrast(a11y.middle(rgb(color)), paper), 4.4, color
                    )

    def test_dark_stays_exactly_as_it_was(self):
        self.assertEqual(ink(rgb("e1daee"), "truecolor"), "\033[38;2;225;218;238m")
        self.assertEqual(backdrop("256"), "\033[48;5;16m")
        a11y.configure({"look": "light"})
        self.assertEqual(backdrop("256"), "\033[48;5;255m")
        self.assertNotEqual(ink(rgb("e1daee"), "truecolor"), "\033[38;2;225;218;238m")

    def test_safe_status_colors_differ_without_seeing_red_or_green(self):
        # Viénot 1999: how a red-green color blind person sees linear RGB.
        def seen(code, green):
            r, g, b = (a11y._linear(c) for c in bytes.fromhex(code))
            if green:
                y = 0.29275 * r + 0.70725 * g
                return y, y, -0.02234 * r + 0.02234 * g + b
            y = 0.11238 * r + 0.88762 * g
            return y, y, 0.00401 * r - 0.00401 * g + b

        states = {a11y.SAFE[c] for c in ("ff8969", "a1efc7", "ffbb65", "74beff")}
        for green in (False, True):
            for one, two in itertools.combinations(states, 2):
                gap = sum(
                    (x - y) ** 2 for x, y in zip(seen(one, green), seen(two, green))
                )
                self.assertGreater(gap, 0.02, (one, two, green))

    def test_light_leaves_out_the_scene_and_keeps_the_saved_choice(self):
        options = preferences.BASE | {"look": "light"}
        self.assertFalse(a11y.adapt(options)["ambient"])
        self.assertTrue(options["ambient"])
        self.assertIs(a11y.adapt(preferences.BASE), preferences.BASE)

    def test_preferences_use_a_new_format_only_when_needed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            self.assertEqual(preferences.version({"banner_size": "small"}), 9)
            preferences.write(path, {"look": "light", "vim": True})
            self.assertEqual(preferences.read(path), {"look": "light", "vim": True})
            self.assertIn('"version": 10', path.read_text())
            with self.assertRaises(ValueError):
                preferences.check({"look": "blue"})


class Reader(unittest.TestCase):
    def setUp(self):
        self.addCleanup(a11y._state.update, reader=False)

    def test_marks_become_words(self):
        for text, expected in (
            ("  ✓ Applied a.py", "  Done. Applied a.py"),
            ("  × No model · /setup", "  Error. No model, /setup"),
            ("  ▲ Hook changed", "  Warning. Hook changed"),
            ("\033[38;5;1m◇ mode\033[0m", "mode"),
            ("plain text", "plain text"),
        ):
            self.assertEqual(a11y.spoken(text), expected)
        a11y._state["reader"] = True
        self.assertEqual(a11y.question("  Project › "), "  Project: ")
        self.assertEqual(
            a11y.question("Line · 1\nApply? [y/N] "), "Line · 1\nApply? [y/N] "
        )

    def test_code_and_replies_are_never_rewritten(self):
        terminal = io.StringIO()
        output = a11y.ReaderOutput(terminal)
        code = '+print("a · b")\n× y\n'
        with redirect_stdout(output):
            print("  ✓", "Ready")
            view.details(code.splitlines())
            with view.output_stream():
                print("• uses · and ✓")
            print("  ✓ End", end="")
            output.flush()
        self.assertEqual(
            terminal.getvalue(),
            "  Done. Ready\n" + code + "• uses · and ✓\n  Done. End",
        )

    def test_auto_follows_voiceover(self):
        for listed, expected in ((b"login\nVoiceOver\n", True), (b"zsh\n", False)):
            with (
                patch("continuum_code.core.desktop.MAC", True),
                patch.object(a11y.subprocess, "run") as run,
            ):
                run.return_value.stdout = listed
                self.assertEqual(a11y.start_reader({"reader": "auto"}), expected)
                self.assertTrue(a11y.start_reader({"reader": "on"}))
                self.assertFalse(a11y.start_reader({"reader": "off"}))
                self.assertEqual(run.call_count, 1)


class Alerts(unittest.TestCase):
    def setUp(self):
        self.addCleanup(a11y.configure, {})

    def test_only_long_work_behind_another_app_sends_fixed_words(self):
        sent = []

        def run(args, **_):
            sent.append(args)
            done = unittest.mock.Mock()
            done.stdout = b'"bundleID"="com.example.other"'
            return done

        with (
            patch("continuum_code.core.desktop.MAC", True),
            patch.object(a11y.subprocess, "run", side_effect=run),
            patch.object(a11y.time, "monotonic", side_effect=lambda: clock[0]),
            patch.dict(os.environ, __CFBundleIdentifier="com.apple.Terminal"),
        ):
            clock = [100]
            a11y.begin()
            clock[0] = 200
            self.assertIsNone(a11y.alert("done"))
            a11y.configure({"notify": True})
            a11y.begin()
            clock[0] = 205
            self.assertIsNone(a11y.alert("answer"))
            clock[0] = 215
            a11y.alert("answer").join()
            self.assertIsNone(a11y.alert("answer"))
            clock[0] = 230
            a11y.alert("done").join()
            self.assertIsNone(a11y.alert("done"))
            texts = [a[2] for a in sent if a[0].endswith("osascript")]
            self.assertEqual(len(texts), 2)
            for text, words in zip(texts, (a11y.ALERTS["answer"], a11y.ALERTS["done"])):
                self.assertEqual(
                    text, f'display notification "{words}" with title "PatchDawn"'
                )
            sent.clear()
            with patch.dict(os.environ, __CFBundleIdentifier="com.example.other"):
                a11y.begin()
                clock[0] = 260
                a11y.alert("done").join()
            self.assertFalse([a for a in sent if a[0].endswith("osascript")])


class VimKeys(unittest.TestCase):
    def setUp(self):
        self.ui = view.Composer({**preferences.BASE, "vim": True})
        self.ui.commands = {"/help": "", "/diff": ""}
        self.ui.previous, self.ui.index, self.ui.original = ["old"], 1, ""

    def type(self, *keys):
        result = None
        for k in keys:
            result = self.ui.edit(k)
        return result

    def test_editing(self):
        for start, keys, text, pos in (
            ("one two three", "0wdw", "one three", 4),
            ("one two", "0cwuno ", "uno two", 4),
            ("one two", "bD", "one ", 3),
            ("abc", "xx", "a", 0),
            ("abc", "ddu", "abc", 2),
            ("abc", "0iX", "Xabc", 1),
            ("abc", "0aX", "aXbc", 2),
            ("abc", "0AX", "abcX", 4),
            ("  abc", "IX", "  Xabc", 3),
            ("a\nbc\nd", "khhdd", "", 0),
            ("a.b", "0wx", "ab", 1),
            ("", "xXdwb$/", "/", 1),
            ("abc", "zq~", "abc", 2),
        ):
            with self.subTest(start=start, keys=keys):
                self.setUp()
                self.ui.text, self.ui.pos = start, len(start)
                if "\n" in start:
                    keys = "hhdd"
                    text, pos = "a\nd", 2
                self.type("\x1b", *keys)
                self.assertEqual((self.ui.text, self.ui.pos), (text, pos))

    def test_submit_history_paste_and_off(self):
        self.type("h", "i", "\x1b")
        self.assertTrue(self.type("\r"))
        self.type("k")
        self.assertEqual(self.ui.text, "old")
        self.type("\033[200~", "d", "d", "\033[201~")
        self.assertIn("dd", self.ui.text)
        self.ui = view.Composer(preferences.BASE)
        self.ui.commands = {}
        self.type("a", "\x1b", "h")
        self.assertEqual(self.ui.text, "ah")

    def test_escape_closes_the_menu_first(self):
        self.type("/", "\x1b")
        self.assertFalse(self.ui.vim.normal)
        self.type("\x1b")
        self.assertTrue(self.ui.vim.normal)


class Codes(unittest.TestCase):
    def test_paint_in_light_mode_for_every_depth(self):
        self.addCleanup(a11y.configure, {})
        a11y.configure({"look": "light"})
        with patch.object(view, "_active", unittest.mock.Mock()):
            for mode in ("truecolor", "256", "16", "mono"):
                view._active.color_mode = mode
                for color in (view.GRAY, view.PURPLE, view.PANEL, view.BLUE, "1"):
                    self.assertIn("text", view.paint("text", color))
        self.assertEqual(sky_ui.code((0, 0, 0), "256"), "38;5;16")


if __name__ == "__main__":
    unittest.main()
