import io
import json
import os
import re
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.terminal import settings, sky_ui
from continuum_code.terminal.preferences import VALUES, Preferences, read, version
from continuum_code.worlds.engine import cell_color
from continuum_code.worlds.engine.singularity import DEFAULTS, WR124, Engine
from continuum_code.worlds.wr124 import stellar_field, wr124


def setUpModule():
    # Scene tests need motion and color whatever the calling terminal asks for.
    env = patch.dict(os.environ, TERM="xterm-256color")
    env.start()
    unittest.addModuleCleanup(env.stop)
    for name in ("NO_COLOR", "CONTINUUM_REDUCE_MOTION", "SSH_CONNECTION", "SSH_TTY"):
        os.environ.pop(name, None)


class View:
    """An engine driven by a fixed clock and a repeatable random source."""

    def __init__(self, width=120, height=34, react=None, **changes):
        base = DEFAULTS | {"theme": WR124, "color": "truecolor"}
        self.engine = Engine(base | changes, react)
        self.size = width, height
        self.now = self.engine.react.last

    def run(self, seconds=1.0, *, rate=12, state=None, **extra):
        react = self.engine.react
        if state:
            react.set(state)
            react.since = self.now
        out = ""
        for _ in range(max(1, round(seconds * rate))):
            self.now += 1 / rate
            out = self.engine.draw(1, 1, *self.size, now=self.now, force=True, **extra)
        return out

    @property
    def scene(self):
        return self.engine.scene

    @property
    def memory(self):
        return self.engine.react.stellar


def light(cells):
    return sum(
        sum(cell_color.split(c >> 8 & 0xFFFFFF)) * (c & 255 > 0)
        + sum(cell_color.split(c >> 32 & 0xFFFFFF))
        for c in cells
    )


class FieldTests(unittest.TestCase):
    def test_textures_wrap_and_repeat(self):
        rng = stellar_field.random.Random(3)
        wave = stellar_field.octave(rng, 8)
        self.assertEqual(len(wave), 65536)
        for i in range(0, 256, 5):
            self.assertLess(abs(wave[i * 256] - wave[i * 256 + 255]), 0.08)
            self.assertLess(abs(wave[i] - wave[255 * 256 + i]), 0.08)
        first = stellar_field.textures(5)
        stellar_field.textures.cache_clear()
        self.assertEqual(first, stellar_field.textures(5))
        self.assertNotEqual(first[0], stellar_field.textures(6)[0])

    def test_oklab_round_trip(self):
        for color in ("180b24", "773b9c", "c24c9d", "e5b779", "c4dfff", "fff8f0"):
            back = stellar_field.to_rgb(*stellar_field.to_lab(color))
            for a, b in zip(bytes.fromhex(color), back):
                self.assertLessEqual(abs(a - b), 3)


class CellTests(unittest.TestCase):
    def test_extra_glyphs_are_single_width_with_plain_fallback(self):
        self.assertEqual(len(cell_color.EXTRA), len(cell_color.WEIGHT))
        self.assertTrue(cell_color.WEIGHT.isascii())
        for char in cell_color.EXTRA:
            self.assertNotIn(unicodedata.east_asian_width(char), "WF")
        cell = cell_color.pack(0xFFFFFF, 0, 0xFF) | wr124.DOTS
        for plain, char in ((False, "⣿"), (True, "@")):
            out = cell_color.encode([-1], [cell], 1, 1, 1, "truecolor", plain)
            self.assertEqual(out[-1], char)
        self.assertIn("48;2;0;0;0", "".join(out))


class SceneTests(unittest.TestCase):
    def test_every_size_and_mode_is_bounded(self):
        sizes = ((1, 1), (24, 4), (32, 9), (60, 15), (80, 24), (165, 44), (262, 64))
        for size in sizes:
            for color in ("truecolor", "256", "16", "mono"):
                view = View(*size, color=color, ascii=color == "mono")
                out = view.run(0.25, inset=min(8, size[1] // 3))
                self.assertEqual(len(view.engine.front), size[0] * size[1])
                for y, x in re.findall(r"\033\[(\d+);(\d+)H", out):
                    self.assertTrue(1 <= int(y) <= size[1] and 1 <= int(x) <= size[0])
                self.assertNotIn("\n", out)
                if color == "mono":
                    self.assertTrue(out.isascii())

    def test_nebula_is_irregular_with_dark_cavities(self):
        for seed in (1, 4, 9):
            view = View(165, 44, wr124_seed=seed, wr124_stars=0.0, wr124_wind=0.0)
            view.run(0.1)
            scene = view.scene
            gas = [a & 15 for a in scene.ink]
            lit = [n for n, a in enumerate(gas) if a]
            self.assertTrue(0.15 < len(lit) / len(gas) < 0.8)
            self.assertGreater(len({a >> 4 for a in scene.ink if a}), 6)
            # A ring around the star must hold both bright gas and voids.
            ring, mirror = [], []
            for n, tone in enumerate(gas):
                x = (n % 165 + 0.5 - scene.cx) / scene.sx
                y = (n // 165 + 0.5 - scene.cy) / scene.sy
                if 0.35 < (x * x + y * y) ** 0.5 < 0.6:
                    ring.append(tone)
                    other = int(2 * scene.cx) - n % 165 - 1
                    if 0 <= other < 165:
                        mirror.append(abs(tone - gas[n // 165 * 165 + other]))
            self.assertGreater(max(ring) - min(ring), 8)
            self.assertGreater(sum(mirror) / len(mirror), 1.2)

    def test_core_is_small_and_brightest(self):
        view = View(165, 44)
        view.run(0.5)
        w = 165
        scene, front = view.scene, view.engine.front
        core = int(scene.cy) * w + int(scene.cx)
        white = [
            n
            for n, c in enumerate(front)
            if min(cell_color.split(c >> 32 & 0xFFFFFF)) > 190
        ]
        self.assertIn(core, white)
        self.assertLess(len(white), 30)

    def test_evolution_is_gradual_and_keeps_its_shape(self):
        view = View(120, 34, wr124_wind=0.0, wr124_stars=0.0)
        view.run(1)
        before = bytes(view.scene.ink)
        view.run(1 / 12)
        step = sum(a != b for a, b in zip(before, view.scene.ink)) / len(before)
        self.assertLess(step, 0.1)
        view.run(20)
        after = view.scene.ink
        self.assertNotEqual(before, bytes(after))
        pairs = [(a & 15, b & 15) for a, b in zip(before, after)]
        overlap = sum(bool(a) == bool(b) for a, b in pairs) / len(pairs)
        self.assertGreater(overlap, 0.85)

    def test_still_scene_does_not_move(self):
        view = View(motion=False)
        view.run(0.2)
        self.assertEqual(view.run(1), "")

    def test_wind_starts_near_the_star_and_moves_outward(self):
        view = View(wr124_turbulence=0.0)
        view.run(0.1)
        first = [(g, g[1]) for g in view.memory.grains]
        view.run(2)
        alive = {id(g) for g in view.memory.grains}
        moved = [g[1] - r for g, r in first if id(g) in alive]
        self.assertGreater(len(moved), 20)
        self.assertGreater(min(moved), 0)
        self.assertLess(wr124.StellarGenesis._grain(view.memory.rng)[1], 0.12)
        for _ in range(4):
            view.run(5, rate=4)
        self.assertLessEqual(len(view.memory.grains), 480)
        self.assertFalse(View(wr124_wind=0.0).run(0.5) == "")

    def test_waves_travel_fade_and_follow_density(self):
        view = View(165, 44)
        view.run(0.5)
        scene, memory = view.scene, view.memory
        scene._pulse(0.9)
        peaks = []
        for _ in range(4):
            view.run(0.4)
            wave = scene._waves()
            if wave:
                peaks.append((max(range(64), key=wave.__getitem__), max(wave)))
        self.assertGreater(len(peaks), 2)
        self.assertLess(peaks[0][0], peaks[-1][0])
        self.assertGreaterEqual(peaks[0][1], peaks[-1][1])
        # Neighbors at one distance get different arrival times.
        ring = {
            scene.reach[n]
            for n in range(len(scene.reach))
            if abs(
                (
                    ((n % 165 + 0.5 - scene.cx) / scene.sx) ** 2
                    + ((n // 165 + 0.5 - scene.cy) / scene.sy) ** 2
                )
                ** 0.5
                - 0.5
            )
            < 0.02
        }
        self.assertGreater(len(ring), 4)
        view.run(6)
        self.assertFalse(memory.pulses)

    def test_cameras_move_layers_and_manual_controls_place_the_star(self):
        for mode in ("orbit", "drift", "deep"):
            view = View(wr124_camera=mode, wr124_camera_speed=4.0)
            view.run(1)
            first = view.scene.yaw, view.scene.sy, view.scene.cx
            view.run(5)
            self.assertNotEqual(first, (view.scene.yaw, view.scene.sy, view.scene.cx))
        view = View(wr124_camera="static")
        view.run(2)
        self.assertEqual((view.scene.yaw, view.scene.pitch), (0.0, 0.0))
        left = View(wr124_camera="manual", wr124_x=-0.5, wr124_tilt=30)
        left.run(0.2)
        self.assertLess(left.scene.cx, view.scene.cx)
        self.assertGreater(left.scene.pitch, 0)

    def test_states_are_eased_and_never_restart_the_scene(self):
        view = View(165, 44)
        view.run(1)
        scene, memory = view.scene, view.memory
        rest = light(view.engine.front)
        flow = memory.flow
        view.run(0.1, state="THINKING")
        self.assertLess(memory.weights["awakening"], 0.4)
        view.run(3, state="THINKING")
        self.assertGreater(memory.weights["awakening"], 0.9)
        self.assertGreater(light(view.engine.front), rest)
        self.assertGreater(memory.core, 1.2)
        view.run(3, state="EXECUTING")
        blue = sum(cell_color.split(c >> 8 & 0xFFFFFF)[2] for c in view.engine.front)
        red = sum(cell_color.split(c >> 8 & 0xFFFFFF)[0] for c in view.engine.front)
        self.assertGreater(blue, red)
        self.assertGreater(memory.wind, 1.8)
        for state, name in (
            ("WAITING FOR APPROVAL", "amber"),
            ("ERROR", "crimson"),
            ("SUCCESS", "bloom"),
        ):
            view.run(0.85, state=state)
            self.assertEqual(max(memory.weights, key=memory.weights.get), name)
        view.run(8, state="CANCELLED")
        self.assertGreater(memory.weights["serenity"], 0.98)
        self.assertIs(view.scene, scene)
        self.assertGreater(memory.flow, flow)

    def test_tool_bursts_are_grouped(self):
        view = View()
        view.run(0.5)
        for _ in range(12):
            view.run(1 / 12, state="EXECUTING")
            view.run(1 / 12, state="THINKING")
        self.assertLessEqual(len(view.memory.pulses), 2)
        view.run(20, state="EXECUTING")
        self.assertLessEqual(len(view.memory.pulses), 3)

    def test_replies_quiet_the_scene(self):
        view = View()
        view.run(0.5)
        view.engine.react.set("STREAMING")
        self.assertEqual(view.engine.draw(1, 1, 120, 34, force=True), "")
        view.run(0.1, state="IDLE")
        self.assertGreater(view.memory.hush, 0.5)
        view.run(8)
        self.assertLess(view.memory.hush, 0.05)

    def test_reactive_and_pulse_switches(self):
        view = View(reactive=False)
        view.run(2, state="EXECUTING")
        self.assertGreater(view.memory.weights["serenity"], 0.99)
        self.assertFalse(view.memory.pulses)
        view = View(wr124_pulses=False)
        view.run(2, state="EXECUTING")
        self.assertFalse(view.memory.pulses)
        self.assertGreater(view.memory.weights["eruption"], 0.8)

    def test_motion_survives_resize_and_options(self):
        view = View()
        view.run(3, state="THINKING")
        memory = view.memory
        clock, weight = memory.clock, memory.weights["awakening"]
        view.size = 90, 28
        view.run(0.1)
        other = View(react=view.engine.react, wr124_quality="ultra")
        other.now = view.now
        other.run(0.1)
        self.assertIs(other.memory, memory)
        self.assertLess(memory.clock - clock, 0.5)
        self.assertGreaterEqual(memory.weights["awakening"], weight - 0.01)

    def test_presets_raise_structure_and_every_option_matters(self):
        count = [wr124.QUALITY[q][0] for q in VALUES["wr124_quality"]]
        self.assertEqual(count, [1, 2, 3, 4])
        self.assertEqual(View(wr124_quality="minimal").run(0.1).isascii(), True)

        def picture(**changes):
            view = View(100, 30, **changes)
            view.run(0.1)
            view.memory.rng.seed(2)
            view.memory.grains.clear()
            view.memory.angle = 9.0
            view.scene.fresh = True
            view.run(1.5, state="EXECUTING")
            return view.engine.front

        # Without the time budget, equal options must draw equal frames.
        self.enterContext(
            patch(
                "continuum_code.worlds.wr124.wr124.time.perf_counter", return_value=0.0
            )
        )
        base = picture()
        self.assertEqual(base, picture())
        for name in DEFAULTS:
            if not name.startswith("wr124_"):
                continue
            extra = (
                {"wr124_camera": "manual"}
                if name in ("wr124_x", "wr124_y", "wr124_tilt")
                else {}
            )
            start = picture(**extra) if extra else base
            other = next(v for v in VALUES[name] if v != DEFAULTS[name])
            self.assertTrue(start != picture(**extra, **{name: other}), name)

    def test_text_stays_opaque_and_scene_recedes_in_chat(self):
        view = View(120, 34)
        view.run(0.5)
        welcome = light(view.engine.front)
        lines = {5: (11, "  message  ", "ffffff")}
        out = view.run(0.5, rate=2, chat=True, lines=lines, clip=(0, 4))
        self.assertIn("  message  ", out)
        front = view.engine.front
        self.assertEqual(front[5 * 120 : 5 * 120 + 11], [-2] * 11)
        self.assertEqual(front[-4 * 120 :], [-2] * 480)
        self.assertLess(light([c for c in front if c >= 0]), welcome * 0.75)
        self.assertGreater(view.scene.cx, 75)

    def test_gas_travels_with_the_star_into_chat(self):
        view = View(165, 44, wr124_camera="static")
        view.run(1, inset=8)
        for _ in range(4):
            view.run(0.4, inset=8, chat=True)
            moving = bytes(view.scene.ink)
            view.scene.fresh = True
            view.run(1 / 12, inset=8, chat=True)
            pairs = list(zip(moving, view.scene.ink))
            same = sum((a & 15 > 5) == (b & 15 > 5) for a, b in pairs)
            self.assertGreater(same / len(pairs), 0.85)
        self.assertGreater(view.scene.cx, 110)

    def test_sustained_cost(self):
        view = View(165, 44)
        view.run(0.5)
        start = view.engine.bytes, view.engine.frames, view.engine.elapsed
        view.run(4, rate=20)
        frames = view.engine.frames - start[1]
        self.assertLess((view.engine.bytes - start[0]) / frames, 30000)
        self.assertLess((view.engine.elapsed - start[2]) / frames, 0.03)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "state")))
        self.enterContext(redirect_stdout(io.StringIO()))
        (root / "work").mkdir()
        self.app = Session(root / "work")
        self.addCleanup(self.app.store.db.close)
        self.prefs = self.app.preferences
        self.path = self.prefs.paths["global"]

    def test_theme_aliases_and_format(self):
        for name in ("WR 124", "wr124-stellar-genesis", "stellar genesis", wr124.TITLE):
            self.app.command("/theme TON 618")
            self.assertEqual(json.loads(self.path.read_text())["version"], 2)
            self.app.command("/theme " + name)
            self.assertEqual(json.loads(self.path.read_text())["version"], 7)
            self.assertEqual(Preferences(self.app.store).options["theme"], WR124)
        self.assertEqual(version({"theme": "Winter Wonderland"}), 5)
        self.assertEqual(version({"theme": "Milky Way"}), 6)

    def test_every_setting_changes_and_saves(self):
        menu = settings.Menu(self.app, "Appearance")
        menu.row = next(i for i, r in enumerate(menu.rows()) if r[0] == "wr124")
        menu.handle("\r")
        self.assertEqual(menu.page, "Stellar Genesis")
        self.assertEqual(menu.shown("motion")["theme"], WR124)
        names = [row[0] for row in menu.rows()]
        self.assertEqual(
            {n for n in names if n.startswith("wr124_")},
            {n for n in DEFAULTS if n.startswith("wr124_")},
        )
        for i, name in enumerate(names):
            menu.row = i
            before = self.prefs.options[name], menu.value(name)
            menu.handle("\r")
            self.assertNotEqual(self.prefs.options[name], before[0])
            self.assertNotEqual(menu.value(name), before[1])
        self.assertEqual(set(read(self.path)), set(names))
        self.assertIsNone(menu.handle("\033"))
        self.assertEqual(menu.rows()[menu.row][0], "wr124")

    def test_header_marks_estimates(self):
        for ascii_only in (False, True):
            text, rows = sky_ui.header(
                165, 44, self.app.model, 5, "truecolor", ascii_only, WR124
            )
            self.assertIn("[ WR 124 ]", text)
            self.assertIn("ly (est.)", text)
            lines = [int(y) for y in re.findall(r"\033\[(\d+);\d+H", text)]
            self.assertLessEqual(max(lines), rows)


if __name__ == "__main__":
    unittest.main()
