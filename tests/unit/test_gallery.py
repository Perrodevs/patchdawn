"""Run every gallery world through the real engine, menu and saved settings."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.memory import observations
from continuum_code.terminal import settings, sky_ui
from continuum_code.terminal.preferences import Preferences, check, version
from continuum_code.worlds.engine.singularity import DEFAULTS, THEMES, Engine
from continuum_code.worlds.gallery import catalog

STATES = (
    "IDLE",
    "THINKING",
    "EXECUTING",
    "WAITING FOR APPROVAL",
    "SUCCESS",
    "ERROR",
    "CANCELLED",
)


class GalleryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                TERM="xterm-256color",
                NO_COLOR="",
                CONTINUUM_REDUCE_MOTION="",
            )
        )

    def engine(self, name, **options):
        base = DEFAULTS | {"theme": name, "color": "truecolor", "scene_time": "day"}
        return Engine(base | options)

    def step(self, e, width=100, height=30, seconds=0.1, **kw):
        return e.draw(1, 1, width, height, now=e.react.last + seconds, force=True, **kw)

    def test_every_world_fills_every_size_and_state(self):
        for name in catalog.WORLDS:
            e = self.engine(name)
            for size in ((1, 1), (24, 4), (40, 12), (100, 30), (190, 50)):
                for state in STATES:
                    with self.subTest(world=name, size=size, state=state):
                        e.react.set(state)
                        self.step(e, *size, inset=min(6, size[1] - 1))
                        self.assertEqual(len(e.front), size[0] * size[1])
                        self.assertTrue(all(0 <= c < 1 << 58 for c in e.front))
            self.assertGreater(len(set(e.front)), 12, name)

    def test_every_world_moves_and_can_stand_still(self):
        for name in catalog.WORLDS:
            with self.subTest(world=name):
                e = self.engine(name)
                self.step(e)
                before = e.front[:]
                for _ in range(12):
                    self.step(e, seconds=0.2)
                self.assertNotEqual(before, e.front)
                still = self.engine(name, motion=False)
                self.step(still)
                self.assertGreater(len(set(still.front)), 12)
                self.assertEqual(self.step(still), "")

    def test_plain_terminals(self):
        for name in catalog.WORLDS:
            for mode in ("16", "mono"):
                with self.subTest(world=name, mode=mode):
                    e = self.engine(name, color=mode, ascii=True)
                    text = self.step(e)
                    self.assertTrue(text.isascii())
                    if mode == "mono":
                        self.assertNotIn("[38", text)
                        self.assertNotIn("[48", text)

    def test_events_tint_every_color_mode(self):
        for name in catalog.WORLDS:
            for mode in ("truecolor", "256", "16", "mono"):
                e = self.engine(name, color=mode)
                for state in STATES:
                    with self.subTest(world=name, mode=mode, state=state):
                        e.react.set(state)
                        e.react.since = e.react.last
                        for _ in range(4):
                            self.step(e, 70, 20)
                        tones = e.scene.tones
                        self.assertTrue(set(e.scene.px) <= set(tones))
                        if mode == "256":
                            self.assertEqual(set(tones), set(tones.other))

    def test_text_rows_stay_clear(self):
        for name in catalog.WORLDS:
            e = self.engine(name)
            lines = {8: (20, "a real reply".ljust(20), "ffffff")}
            self.step(e, chat=True, lines=lines, clip=(3, 2))
            self.assertTrue(all(c == -2 for c in e.front[800:820]), name)
            self.assertTrue(all(c == -2 for c in e.front[:300]), name)
            self.assertTrue(all(c == -2 for c in e.front[-200:]), name)

    def test_chat_dims_the_scene(self):
        def light(cells):
            return sum(
                (c >> 48 & 255) + (c >> 40 & 255) + (c >> 32 & 255) for c in cells
            )

        for name in catalog.WORLDS:
            bright, chat = self.engine(name), self.engine(name)
            self.step(bright)
            self.step(chat, chat=True)
            self.assertLess(light(chat.front), 0.8 * light(bright.front), name)

    def test_success_leaves_something_new(self):
        e = self.engine("Pillars of Creation")
        self.step(e)
        for count in (1, 2):
            e.react.set("SUCCESS")
            e.react.since = e.react.last
            for _ in range(3):
                self.step(e)
            self.assertEqual(len(e.react.gallery.births), count)
            e.react.set("IDLE")
            self.step(e, 80, 24)
        self.assertEqual(len(e.react.gallery.births), 2)
        for name in ("Code Rain", "Pixel Aquarium", "Floating Islands"):
            e = self.engine(name, reactive=False)
            e.react.set("SUCCESS")
            self.step(e)
            self.assertEqual(e.react.gallery.wins, 0)

    def test_network_shows_the_real_activity(self):
        e = self.engine("Living Network")

        def busiest(state):
            e.react.set(state)
            for _ in range(20):
                self.step(e, seconds=0.2)
            power = e.scene.power
            return max(power, key=power.get)

        self.assertEqual(busiest("THINKING"), "read")
        with patch.object(observations, "writing", return_value=1):
            self.assertEqual(busiest("THINKING"), "write")
        self.assertEqual(busiest("EXECUTING"), "test")

    def test_hour_and_season(self):
        for name in ("Deep Ocean", "Japanese Garden", "Floating Islands"):
            frames = []
            for moment in catalog.VALUES["scene_time"][1:]:
                e = self.engine(name, scene_time=moment)
                self.step(e)
                frames.append(tuple(e.front))
            self.assertEqual(len(set(frames)), 4, name)
        e = self.engine("Japanese Garden")
        frames = set()
        for season in catalog.VALUES["scene_season"][1:]:
            e = self.engine("Japanese Garden", scene_season=season)
            self.step(e)
            frames.add(tuple(e.front))
        self.assertEqual(len(frames), 4)
        # A changed hour repaints an open scene.
        before = e.scene.base[:]
        e.options["scene_time"] = "night"
        self.step(e)
        self.assertNotEqual(before, e.scene.base)

    def test_no_fast_flashes(self):
        """Average light must not swing quickly. Checked at the busiest pace."""

        def light(e):
            # Green of both halves. An empty glyph shows the paper twice.
            return sum(
                (c >> 40 & 255) + (c >> (16 if c & 255 else 40) & 255) for c in e.front
            ) / (2 * len(e.front))

        for name in catalog.WORLDS:
            e = self.engine(name)
            e.react.set("THINKING")
            levels = []
            for _ in range(700):
                self.step(e, 60, 18)
                levels.append(light(e))
            swings = [
                max(levels[i : i + 5]) - min(levels[i : i + 5]) for i in range(10, 690)
            ]
            self.assertLess(max(swings), 26, name)

    def test_menu_command_and_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "project").mkdir()
            with patch.dict(os.environ, CONTINUUM_HOME=str(root / "data")):
                app = Session(root / "project")
                self.addCleanup(app.store.db.close)
                with redirect_stdout(io.StringIO()):
                    app.command("/theme neon city")
                    self.assertEqual(
                        Preferences(app.store).options["theme"], "Neon City"
                    )
                    app.command("/theme japan")
                self.assertEqual(
                    Preferences(app.store).options["theme"], "Japanese Garden"
                )
                for wrong in ("p", "nowhere"):
                    with self.assertRaisesRegex(ValueError, "Pixel Aquarium"):
                        settings.shortcut(app, "/theme", wrong, None)
                saved = json.loads(Preferences(app.store).paths["global"].read_text())
                self.assertEqual(saved["version"], 8)
        for name in catalog.WORLDS:
            self.assertIn(name, THEMES)
            self.assertEqual(version({"theme": name}), 8)
            check({"theme": name})
            title, facts = sky_ui.CARDS[name]
            self.assertLessEqual(len(title), 24)
            self.assertTrue(all(len(f) <= 31 for f in facts), name)
        self.assertEqual(version({"scene_time": "night"}), 8)
        self.assertEqual(version({"theme": "wr124-stellar-genesis"}), 7)
        rows = [row[0] for row in settings.SUBPAGES[settings.WORLDS]]
        self.assertEqual(
            sorted(rows), sorted("world:" + v for v in (*THEMES, "Original"))
        )


if __name__ == "__main__":
    unittest.main()
