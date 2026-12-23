"""Invariants of the live compositor, including foreground and restored history."""

import codecs
import io
import os
import re
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.terminal import console_view as view
from continuum_code.terminal.transcript import SessionOutput, Transcript, cells, wrap
from continuum_code.worlds.engine.singularity import DEFAULTS, Engine


class ViewportTests(unittest.TestCase):
    def test_wrap_and_scroll(self):
        line = "   🌟你好 e\u0301 + 5"
        parts = list(wrap(line, 6))
        self.assertEqual("".join(parts), line)
        self.assertTrue(all(cells(p) <= 6 for p in parts))
        log = Transcript()
        log.write("\n".join(str(n) for n in range(100)) + "\n")
        log.layout(12, 10)
        self.assertTrue(log.scroll("wheel-up"))
        self.assertEqual(next(log.visible())[0], "87")
        log.scroll("\033[1;5H")
        self.assertEqual(next(log.visible())[0], "0")
        log.layout(12, 200)
        self.assertEqual(log.offset, 0)
        self.assertEqual(len(list(log.visible())), 100)

    def test_no_stdout_escape_or_history_mutation(self):
        log = Transcript()
        history = [{"kind": "request", "role": "user", "content": "hello"}]
        log.bind(history)
        ui = SimpleNamespace(log=log, compact=True, full=False)
        tty = io.StringIO()
        out = SessionOutput(ui, tty, threading.RLock())
        print("\x1b[35mPurple\x1b[0m   \x1b[2J", file=out)
        self.assertEqual(tty.getvalue(), "")
        log.bind(history)
        log.layout(80, 10)
        text = str(list(log.visible()))
        self.assertIn("hello", text)
        self.assertIn("Purple", text)
        self.assertNotIn("\x1b", text)
        self.assertEqual(len(history), 1)
        log.bind([])
        self.assertFalse(log.records)
        ui.compact = False
        ui.full = True
        print("Session paused", file=out)
        self.assertEqual(ui.notice, "Session paused")
        self.assertEqual(tty.getvalue(), "")
        ui.full = False
        print("shell", file=out)
        self.assertEqual(tty.getvalue(), "shell\n")

    def test_limits(self):
        log = Transcript()
        log.write(("y" * 350 + "\n") * 4300)
        log.layout(32, 24)
        self.assertLessEqual(log.chars, 1_000_000)
        self.assertLessEqual(len(log.records), 4000)
        self.assertLessEqual(len(log.rows), 12000)
        self.assertEqual(len(list(log.visible())), 24)

    def test_mouse_is_never_typed_into_draft(self):
        editor = view.Composer()
        editor.compact = True
        editor.text = "draft"
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        os.write(w, b"\033[<64;3;9M\033[<65;3;9M\033[<0;1;1m\033[M\x60!!\033[M\x61!!")
        for expected in ("wheel-up", "wheel-down", "", "wheel-up", "wheel-down"):
            k = view.key(r, codecs.getincrementaldecoder("utf8")())
            self.assertEqual(k, expected)
            editor.edit(k)
        self.assertEqual(editor.text, "draft")


class UniverseTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"TERM": "xterm-256color"}, clear=True)
        )

    def test_wide_change_never_overwrites_foreground(self):
        engine = Engine(DEFAULTS)
        w, h = 268, 65
        lines = {29: (142, "  test".ljust(142), "ffffff")}
        first = engine.draw(1, 1, w, h, lines=lines, clip=(2, 3))
        self.assertNotIn("\n", first)
        self.assertIn("  test", first)
        self.assertEqual(len(engine.front), w * h)
        self.assertEqual(engine.front[29 * w : 29 * w + 142], [-2] * 142)
        self.assertIn("\033[62;1H", first)
        delta = engine.draw(1, 1, w, h, lines=lines, clip=(2, 3), now=engine.due)
        for y, x in re.findall(r"\[(\d+);(\d+)H", delta):
            self.assertTrue(3 <= int(y) <= 62 and 1 <= int(x) <= w)
            if int(y) == 30:
                self.assertGreater(int(x), 142)
        self.assertNotIn("test", delta)
        reveal = engine.draw(1, 1, w, h, now=engine.due)
        self.assertIn("\033[30;1H", reveal)
        self.assertNotIn(-2, engine.front)

    def test_scale_and_sky_persist(self):
        e = Engine(DEFAULTS)
        start = e.react.last
        e.draw(1, 1, 165, 44, inset=8, now=start)
        scene = e.scene
        for t, scale in [(0.3, 0.85), (0.6, 0.7), (1.0, 0.7)]:
            e.draw(
                1, 1, 165, 44, inset=8, now=start + t, chat=True, transition_start=start
            )
            self.assertIs(e.scene, scene)
            self.assertAlmostEqual(scene.projection[0], scale)
        self.assertGreater(e.react.phase, 0)
        self.assertTrue(scene.stars and scene.dust and scene.projected)
        self.assertGreater(len(scene.projected), 200)

    def test_visible_layers_independent(self):
        for changes in ({"focus": True}, {"universe": False}, {"ambient": False}):
            e = Engine(DEFAULTS | changes)
            e.draw(1, 1, 160, 42, chat=True)
            self.assertIsNone(e.scene)
            self.assertFalse(any(e.front))
        e = Engine(DEFAULTS | {"conversation": False, "stars": False, "nebula": False})
        e.draw(1, 1, 160, 42, chat=True)
        self.assertTrue(any(e.front))
        self.assertFalse(any(0 < n < 26 for n in e.front))
        self.assertEqual(e.draw(1, 1, 160, 42, chat=True, now=e.react.last), "")

    def test_jets_and_color_blend(self):
        for changes, active in [
            ({}, True),
            ({"jets": False}, False),
            ({"reactive": False}, False),
        ]:
            e = Engine(DEFAULTS | changes)
            e.draw(1, 1, 160, 42, chat=True)
            prev = e.react.colors
            e.react.set("EXECUTING")
            e.draw(1, 1, 160, 42, chat=True, now=e.react.last + 0.1)
            self.assertEqual(0 < e.react.jets < 1, active)
            if active:
                self.assertNotEqual(e.react.colors, prev)
            before = e.react.jets
            e.react.set("CANCELLED")
            e.draw(1, 1, 160, 42, chat=True, now=e.react.last + 0.2)
            self.assertLessEqual(e.react.jets, before)

    def test_intensity_is_independent(self):
        def frame(intensity, chat):
            e = Engine(DEFAULTS | {"motion": False, "intensity": intensity})
            return e.draw(1, 1, 150, 48, chat=chat)

        self.assertEqual(frame(1.0, True), frame(0.6, True))
        self.assertNotEqual(frame(1.0, False), frame(0.6, False))
