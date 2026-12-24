"""Both welcome surfaces share settings, including after a restart."""

import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.terminal import banner, preferences, settings, sky_ui
from continuum_code.terminal import console_view as view
from continuum_code.terminal.terminal_ui import Terminal


class BannerTests(unittest.TestCase):
    def test_original_screens_and_resizing(self):
        picker = banner.render(124, 66, {})
        self.assertEqual(tuple(zip(banner.LOGO, banner.PICKER)), picker)
        scene = banner.render(254, 61, {}, scene=True)
        self.assertTrue(scene[0][0].startswith("######%"))
        self.assertEqual(scene[0][1], banner.WELCOME[0])
        self.assertEqual(len(banner.render(126, 61, {}, scene=True)), 3)
        for width, height, count in [
            (254, 61, 5),
            (126, 61, 3),
            (80, 24, 5),
            (42, 20, 1),
            (254, 12, 1),
        ]:
            self.assertEqual(
                len(banner.render(width, height, {"banner_size": "large"}, scene=True)),
                count,
            )

    def test_sizes_styles_and_palettes(self):
        for size, count in [("small", 3), ("auto", 5), ("large", 5), ("line", 1)]:
            for style in banner.VALUES["banner_style"]:
                for palette in banner.VALUES["banner_palette"]:
                    opts = {
                        "banner_size": size,
                        "banner_style": style,
                        "banner_palette": palette,
                    }
                    lines = banner.render(254, 61, opts)
                    self.assertEqual(len(lines), count)
                    first = banner.render(254, 61, opts | {"banner_reverse": True})[0]
                    self.assertEqual(
                        first[1], banner.PALETTES.get(palette, banner.PICKER)[-1]
                    )
                    self.assertTrue(
                        all(
                            t.isascii()
                            for t, _ in banner.render(254, 61, opts | {"ascii": True})
                        )
                    )
        self.assertNotEqual(
            banner.render(120, 40, {"banner_style": "dots"}), banner.render(120, 40, {})
        )

    def test_header_and_reserved_rows_stay_in_sync(self):
        model = SimpleNamespace(provider="demo")
        for width, height in [
            (254, 61),
            (126, 61),
            (80, 22),
            (46, 26),
            (32, 12),
            (32, 9),
        ]:
            for size in banner.VALUES["banner_size"]:
                opts = {
                    "banner_size": size,
                    "banner_palette": "aurora",
                    "banner_style": "dots",
                }
                content, rows = sky_ui.header(
                    width, height, model, 20, "256", True, "Saturn", options=opts
                )
                self.assertTrue(content.isascii())
                self.assertEqual(rows, sky_ui.header_height(width, height, opts))
                self.assertIn("PatchDawn", content)
                if width >= 114:
                    self.assertIn("SATURN", content)
                for y, x in re.findall(r"\x1b\[(\d+);(\d+)H", content):
                    self.assertTrue(1 <= int(y) <= rows and 1 <= int(x) <= width)

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(
                os.environ,
                CONTINUUM_HOME=str(self.root / "private"),
                TERM="xterm-256color",
                NO_COLOR="",
            )
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        project = self.root / "project"
        project.mkdir()
        self.session = Session(project)
        self.addCleanup(self.session.store.db.close)
        self.prefs = self.session.preferences

    def test_menu_save_preview_reset_and_scope(self):
        self.prefs.update({"theme": "Saturn", "fps": 10})
        menu = settings.Menu(self.session, "Banner")
        for key in (" ", "\033[B", " ", "\033[B", " ", "\033[B", " "):
            menu.handle(key)
        restored = preferences.Preferences(self.session.store)
        self.assertEqual(restored.options["banner_size"], "small")
        self.assertEqual(restored.options["banner_palette"], "dawn")
        self.assertEqual(
            json.loads(self.prefs.paths["global"].read_text())["version"], 9
        )
        self.assertEqual(preferences.global_options(), restored.options)
        menu.handle("g")
        self.prefs.update({"banner_size": "line"})
        picker, scene = menu.banner_samples(254, 61)
        self.assertEqual(len(picker[1]), 3)
        self.assertEqual(len(scene[1]), 1)
        menu.row = 4
        menu.handle(" ")
        self.assertEqual(self.prefs.options["banner_size"], "small")
        menu.handle("g")
        menu.handle(" ")
        self.assertEqual(
            preferences.read(self.prefs.paths["global"]), {"theme": "Saturn", "fps": 10}
        )
        self.assertEqual(
            json.loads(self.prefs.paths["global"].read_text())["version"], 8
        )

    def test_preview_fits_split_and_full_terminal(self):
        self.prefs.update(
            {"banner_palette": "dawn", "banner_style": "dots", "color": "truecolor"}
        )
        for w, h in [(254, 61), (126, 61), (80, 32), (40, 18)]:
            menu = settings.Menu(self.session, "Banner")
            ui = SimpleNamespace(width=w, bottom=h, margin=0)
            with patch.object(view, "frame") as frame:
                menu.draw(ui)
                menu.draw(ui)
                frame.assert_called_once()
                text = frame.call_args.args[0]
                self.assertIn("Project picker", text)
                self.assertIn("⣿", text)
                if h >= 32:
                    self.assertIn("Welcome  /  current project", text)
                for y, x in re.findall(r"\x1b\[(\d+);(\d+)H", text):
                    self.assertTrue(1 <= int(y) <= h + 5 and 1 <= int(x) <= w)

    def test_first_picker_does_not_create_state(self):
        fresh = self.root / "new"
        with patch.dict(os.environ, CONTINUUM_HOME=str(fresh)):
            Terminal().picker(self.root)
        self.assertFalse(fresh.exists())

    def test_plain_picker_uses_global_without_project_override(self):
        self.prefs.update({"banner_size": "line", "ascii": True})
        self.prefs.scope = "project"
        self.prefs.update({"banner_size": "large"})
        with patch.dict(os.environ, NO_COLOR="1"):
            Terminal().picker(self.root)
        self.assertIn("~ PATCHDAWN", self.out.getvalue())
        self.assertNotIn("\x1b", self.out.getvalue())

    def test_direct_menu_and_invalid_values(self):
        with patch("builtins.input", side_effect=["1", ""]):
            self.session._command("/settings banner")
        self.assertEqual(self.prefs.options["banner_size"], "small")
        self.assertIn("Settings / Banner", self.out.getvalue())
        for bad in [
            {"banner_size": "huge"},
            {"banner_reverse": 1},
            {"banner_palette": "\033[2J"},
        ]:
            with self.assertRaises(ValueError):
                self.prefs.update(bad)
