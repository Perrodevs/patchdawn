"""Exercise real direct cells, clocks, stored settings and the command dispatcher."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.terminal import settings, sky_ui
from continuum_code.terminal.preferences import Preferences, check, version
from continuum_code.worlds.engine import cell_color
from continuum_code.worlds.engine.singularity import DEFAULTS, Engine
from continuum_code.worlds.milky_way import milky_way


class SkyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                TERM="xterm-256color",
                NO_COLOR="",
                CONTINUUM_REDUCE_MOTION="",
            )
        )

    def sky(self, width=114, height=34, **opts):
        e = Engine(DEFAULTS | {"theme": "Milky Way", "color": "truecolor"} | opts)
        self.advance(e, width, height)
        return e

    def advance(self, e, width=114, height=34, **kw):
        return e.draw(1, 1, width, height, now=e.react.last + 0.08, force=True, **kw)

    def test_reproducible_dust_and_concentrated_stars(self):
        e = self.sky(164, 43)
        self.assertEqual(e.front, self.sky(164, 43).front)
        self.assertNotEqual(e.front, self.sky(164, 43, mw_seed=618).front)
        self.assertNotEqual(e.front, self.sky(164, 43, mw_dust=0.0).front)
        self.assertGreater(sum(len(layer) for layer in e.scene.layers), 1500)

        def stars(start, end):
            return sum(bool(v & 255) for v in e.front[164 * start : 164 * end])

        self.assertGreater(stars(16, 26), 3 * stars(0, 10))
        self.assertEqual(
            e.scene.field.sample(e.scene.field.column(0), 18),
            e.scene.field.sample(e.scene.field.column(164), 18),
        )

    def test_subcells_and_compatibility(self):
        self.assertLessEqual(len(cell_color.GLYPHS), 256)
        self.assertEqual(len(cell_color.GLYPHS), len(cell_color.ASCII))
        for mode in ("truecolor", "256", "16", "mono"):
            for variant in ({"ascii": True}, {"mw_chars": "ASCII"}):
                e = self.sky(color=mode, **variant)
                e.invalidate()
                text = self.advance(e)
                self.assertTrue(text.isascii())
                if mode == "mono":
                    self.assertNotIn("[38", text)
                    self.assertNotIn("[48", text)
        e = self.sky(mw_chars="Braille")
        self.assertTrue(any((c & 255) >= cell_color.DOT_START for c in e.front))

    def test_layers_and_modes(self):
        for mode in milky_way.VALUES["mw_camera"]:
            e = self.sky(mw_camera=mode)
            cam = e.scene.camera
            for _ in range(15):
                self.advance(e)
            if mode in ("Static", "Manual"):
                self.assertEqual(cam.turns, [0, 0, 0])
            else:
                self.assertGreater(cam.turns[-1], cam.turns[0])
            self.advance(e, 76, 20)
            self.assertIs(cam, e.scene.camera)
        e = self.sky(mw_parallax=False)
        self.assertEqual(len(set(e.scene.camera.turns)), 1)
        self.assertNotEqual(
            self.sky(mw_camera="Manual", mw_position=25).front,
            self.sky(mw_camera="Manual").front,
        )

    def test_manual_position_blends_without_reseeding(self):
        e = self.sky(mw_camera="Manual")
        e.options["mw_position"] = 25
        cam = e.scene.camera
        self.advance(e)
        self.assertTrue(0 < cam.origin < 0.25)
        for _ in range(32):
            self.advance(e)
        self.assertAlmostEqual(cam.origin, 0.25)

    def test_star_gas_and_camera_controls_affect_the_world(self):
        baseline = self.sky()
        for key, value in (
            ("mw_nebula", 0.0),
            ("mw_brightness", 0.0),
            ("mw_density", 0.5),
            ("mw_scale", 1.25),
            ("mw_tilt", -8),
            ("mw_core", 0.0),
        ):
            with self.subTest(key=key):
                self.assertNotEqual(baseline.front, self.sky(**{key: value}).front)
        self.assertGreater(
            self.sky(mw_speed=2.0).scene.camera.turns[0], baseline.scene.camera.turns[0]
        )
        off = self.sky(mw_meteors=False)
        for e in (baseline, off):
            e.react.set("SUCCESS")
            e.react.since = e.react.last
            for _ in range(6):
                self.advance(e)
        self.assertNotEqual(baseline.front, off.front)

    def test_static_twinkle_and_disabled_motion(self):
        e = self.sky(mw_camera="Static")
        self.assertTrue(self.advance(e))
        for options in (
            {"motion": False},
            {"mw_camera": "Static", "mw_twinkle": False},
        ):
            e = self.sky(**options)
            self.assertFalse(self.advance(e))

    def test_every_reaction_keeps_the_same_field(self):
        e = self.sky()
        scene = e.scene
        for state, target in (
            ("THINKING", 0xFFAB2C),
            ("EXECUTING", 0x387BFF),
            ("WAITING FOR APPROVAL", 0xFFB644),
            ("ERROR", 0xF35459),
            ("SUCCESS", 0xFFF1D5),
        ):
            e.react.set(state)
            e.react.since = e.react.last
            for _ in range(11):
                self.advance(e)
            self.assertIs(e.scene, scene)
            self.assertGreater(scene.camera.glow, 0)
            self.assertEqual(scene.camera.tint, target)
        self.assertLess(scene.camera.since_success, 1.4)
        e.react.set("CANCELLED")
        e.react.since = e.react.last
        speed = scene.camera.rate
        self.advance(e)
        self.assertLess(scene.camera.rate, speed)
        for _ in range(15):
            self.advance(e)
        self.assertEqual(e.react.state, "IDLE")
        e.react.set("STREAMING")
        before = e.frames
        for _ in range(100):
            self.assertEqual(self.advance(e), "")
        self.assertEqual(before, e.frames)

    def test_disabled_reactivity(self):
        e = self.sky(reactive=False)
        e.react.set("SUCCESS")
        self.advance(e)
        self.assertEqual(e.scene.camera.glow, 0)
        self.assertIsNone(e.scene.camera.success_event)

    def test_opaque_chat_and_clip(self):
        e = self.sky()
        scene = e.scene
        lines = {5: (12, "hello world!", "ffffff")}
        for _ in range(6):
            self.advance(e, lines=lines, clip=(2, 3), chat=True)
            self.assertEqual(e.front[570:582], [-2] * 12)
            self.assertTrue(all(v == -2 for v in e.front[-342:] + e.front[:228]))
        self.assertIs(scene, e.scene)
        self.assertGreater(sum(bool(v & 255) for v in e.front if v >= 0), 300)
        self.advance(e)
        self.assertNotIn(-2, e.front)

    def test_tiny_and_reused_buffers(self):
        e = self.sky()
        for w, h in ((1, 1), (24, 4), (48, 10), (164, 43)):
            self.advance(e, w, h)
            pair = {id(e.back), id(e.front)}
            self.advance(e, w, h)
            self.assertEqual(pair, {id(e.back), id(e.front)})
            self.assertEqual(len(e.front), w * h)
        e.clear()
        self.assertIsNone(e.scene)


class MenuTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        self.enterContext(redirect_stdout(io.StringIO()))
        project = root / "project"
        project.mkdir()
        self.app = Session(project)
        self.addCleanup(self.app.store.db.close)
        self.prefs = self.app.preferences

    def test_live_selection_persistence_and_card(self):
        self.app.command("/theme milky way")
        self.assertEqual(Preferences(self.app.store).options["theme"], "Milky Way")
        self.assertEqual(
            json.loads(self.prefs.paths["global"].read_text())["version"], 6
        )
        for name in (
            "Original",
            "Winter Wonderland",
            "TON 618",
            "Milky Way — Galactic Panorama",
        ):
            self.app.command("/theme " + name)
            self.assertEqual(self.prefs.options["theme"], name.split(" — ")[0])
        card, _ = sky_ui.header(
            164, 43, self.app.model, 17, "truecolor", False, "Milky Way"
        )
        for item in ("MILKY WAY", "100,000", "100-400", "13.6", "83% free"):
            self.assertIn(item, card)
        self.assertEqual(version({"theme": "Winter Wonderland"}), 5)

    def test_preview_settings_and_scope(self):
        menu = settings.Menu(self.app, "Appearance")
        menu.row = next(i for i, r in enumerate(menu.rows()) if r[0] == "milky")
        menu.handle("\r")
        self.assertEqual(menu.page, "Milky Way")
        self.assertEqual(len(menu.rows()), 20)
        menu.handle("g")
        for i, (name, _, _) in enumerate(menu.rows()):
            menu.row = i
            self.assertEqual(menu.shown(name)["theme"], "Milky Way")
            old = self.prefs.options[name]
            menu.handle(" ")
            self.assertNotEqual(old, Preferences(self.app.store).options[name])
        menu.handle("\033")
        self.assertEqual(menu.rows()[menu.row][0], "milky")
        self.assertEqual(self.prefs.options["theme"], "TON 618")
        self.assertFalse(self.prefs.paths["global"].exists())
        with self.assertRaises(ValueError):
            check({"mw_seed": True})
