"""Terminal-visible deltas and frame deadlines, independent of host speed."""

import os
import unittest
from unittest.mock import patch

from continuum_code.terminal import console_view
from continuum_code.worlds.engine.cell_color import GLYPH, encode, pack
from continuum_code.worlds.engine.singularity import DEFAULTS, Engine


class DeltaTests(unittest.TestCase):
    def test_invisible_fade_skips_ansi_but_keeps_cursor_and_reveals(self):
        before = pack(0xFF0000, 0x000000, GLYPH["*"])
        after = pack(0xFE0000, 0x010101, GLYPH["*"])
        front = [-2, before, before, before]
        back = [before, after, pack(0x00FF00, 0, GLYPH["*"]), -2]
        out = "".join(encode(front, back, 4, 3, 5, "256", False))
        self.assertEqual(out.count("*"), 2)
        self.assertIn("\033[3;5H", out)
        self.assertIn("\033[3;7H", out)
        self.assertEqual(out.count("48;5;"), 1)
        self.assertEqual(encode([before], [after], 1, 1, 1, "256", False), [])
        self.assertIn("*", encode([before], [after], 1, 1, 1, "truecolor", False))

    def test_space_and_ascii_fallback_keep_visible_differences(self):
        for mode in ("256", "truecolor"):
            a = pack(0, 0)
            b = pack(0xFFFFFF, 0)
            self.assertFalse(encode([a], [b], 1, 1, 1, mode, False))
            self.assertTrue(encode([a], [pack(0, 0xFFFFFF)], 1, 1, 1, mode, False))
        a = pack(0xFFFFFF, 0, GLYPH["·"])
        b = pack(0xFFFFFF, 0, GLYPH["."])
        self.assertFalse(encode([a], [b], 1, 1, 1, "256", True))
        self.assertTrue(encode([a], [b], 1, 1, 1, "256", False))


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"TERM": "xterm-256color"}, clear=True)
        )

    def test_palette_burst_and_repaint_do_not_stall_the_next_frame(self):
        engine = Engine(DEFAULTS)
        for repaint in (True, False, False, False):
            engine._schedule(1, 0.012, 160000, repaint)
            self.assertGreaterEqual(engine.hz, 15)
            self.assertLess(engine.due - 1, 0.07)
        engine._schedule(2, 0.12, 240000, True)
        self.assertEqual(engine.hz, 20)

    def test_backpressure_and_recovery(self):
        engine = Engine(DEFAULTS)
        for _ in range(10):
            engine.record_write(0.08)
            engine._schedule(1, 0.003, 500, False)
        self.assertLess(engine.hz, 10)
        for _ in range(10):
            engine._schedule(1, 0.003, 500, False)
        self.assertEqual(engine.hz, 20)
        for _ in range(10):
            engine._schedule(1, 0.05, 500, False)
        self.assertLess(engine.hz, 10)

    def test_fixed_rate_and_ssh(self):
        for adaptive, low, expected in (
            (False, False, 24),
            (False, True, 6),
            (True, True, 2),
        ):
            engine = Engine(dict(DEFAULTS, fps=24, adaptive=adaptive, low_power=low))
            engine._schedule(1, 0.001, 32000, False)
            self.assertEqual(engine.hz, expected)

    def test_waits_follow_frame_deadline_unless_paused(self):
        ui = console_view.Composer()
        ui.width, ui.bottom, ui.compact = 254, 61, True
        ui.engine.due = 5.025
        with patch("time.monotonic", return_value=5):
            for limit in (0.06, 0.09, 0.1):
                self.assertAlmostEqual(ui.refresh_delay(limit), 0.025)
            ui.engine.react.set("STREAMING")
            self.assertEqual(ui.refresh_delay(0.06), 0.06)
            ui.engine.react.set("EXECUTING")
            ui.options["pause_busy"] = True
            self.assertEqual(ui.refresh_delay(0.06), 0.06)
            ui.engine.react.set("IDLE")
            ui.options["focus"] = True
            self.assertEqual(ui.refresh_delay(0.09), 0.09)

    def test_invalidation_restores_a_frozen_sky_once(self):
        engine = Engine(dict(DEFAULTS, motion=False))
        initial = engine.draw(1, 1, 60, 24)
        engine.invalidate()
        self.assertEqual(engine.draw(1, 1, 60, 24), initial)
        self.assertFalse(engine.draw(1, 1, 60, 24))
