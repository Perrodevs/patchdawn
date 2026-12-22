import os
import re
import unittest
from unittest.mock import patch

from singularity import DEFAULTS, Engine, Reaction, depth


class SceneTests(unittest.TestCase):
    def test_levels_and_ascii(self):
        for env, expected in [
            ({"TERM": "dumb"}, "mono"),
            ({"TERM": "vt100"}, "16"),
            ({"TERM": "xterm-256color"}, "256"),
            ({"COLORTERM": "truecolor"}, "truecolor"),
            ({"NO_COLOR": "1"}, "mono"),
        ]:
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(depth(), expected)
                frame = Engine({**DEFAULTS, "ascii": True}).draw(3, 2, 126, 40)
                self.assertTrue(frame.isascii())
                self.assertEqual("38;2;" in frame, expected == "truecolor")
                self.assertEqual("38;5;" in frame, expected == "256")
                if expected == "mono":
                    self.assertNotRegex(frame, r"\x1b\[[1-9][0-9;]*m")

    def test_differential_and_geometry(self):
        scene = Engine(DEFAULTS)
        now = scene.react.last
        first = scene.draw(7, 1, 126, 46, now=now)
        self.assertFalse(scene.draw(7, 1, 126, 46, now=now))
        self.assertEqual(scene.front[22 * 126 + 63], 0)
        self.assertGreater(max(scene.front), 20)
        delta = scene.draw(7, 1, 126, 46, now=now + 0.1)
        self.assertLess(len(delta), len(first))
        self.assertIn("[4;2H", scene.draw(4, 2, 44, 10))
        for y, x in re.findall(r"\[(\d+);(\d+)H", delta):
            self.assertTrue(7 <= int(y) < 53 and 1 <= int(x) <= 126)
        self.assertLessEqual(len(scene.scene.dust), 180)

    def test_still_and_states(self):
        scene = Engine({**DEFAULTS, "motion": False})
        scene.draw(1, 1, 50, 16)
        self.assertFalse(scene.draw(1, 1, 50, 16, now=scene.react.last + 2))
        scene.react.set("STREAMING")
        self.assertFalse(scene.draw(1, 1, 80, 24, force=True))
        react = Reaction()
        for state, color in [
            ("THINKING", "gold"),
            ("EXECUTING", "blue"),
            ("WAITING FOR APPROVAL", "gold"),
            ("ERROR", "red"),
        ]:
            react.set(state)
            self.assertEqual(react.step(react.since + 0.1, DEFAULTS)[2], color)
        for state in ("CANCELLED", "SUCCESS", "ERROR"):
            react.set(state)
            react.step(react.since + 1, DEFAULTS)
            self.assertEqual(react.state, "IDLE")
