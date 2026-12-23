import io
import json
import os
import re
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core.app import Session
from continuum_code.terminal import settings, sky_ui
from continuum_code.terminal.preferences import (
    VALUES,
    Preferences,
    Unsupported,
    read,
    version,
)
from continuum_code.worlds.engine import cell_color
from continuum_code.worlds.engine.singularity import (
    DEFAULTS,
    THEMES,
    WINTER,
    WR124,
    Engine,
    Reaction,
)
from continuum_code.worlds.winter import winter_light
from continuum_code.worlds.winter.winter import FLAKES, LAKE, SKY, WinterWonderland
from continuum_code.worlds.wr124.wr124 import TITLE


def setUpModule():
    # Scene tests need motion and color whatever the calling terminal asks for.
    env = patch.dict(os.environ, TERM="xterm-256color")
    env.start()
    unittest.addModuleCleanup(env.stop)
    for name in ("NO_COLOR", "CONTINUUM_REDUCE_MOTION", "SSH_CONNECTION", "SSH_TTY"):
        os.environ.pop(name, None)


def options(**changes):
    return DEFAULTS | {
        "theme": WINTER,
        "color": "truecolor",
        "winter_time": "fixed",
        "winter_hour": 21,
        **changes,
    }


class Clocked:
    """An engine driven by a fixed clock and a repeatable random source."""

    def __init__(self, width=120, height=34, **changes):
        self.engine = Engine(options(**changes))
        self.engine.react.memory.rng.seed(4)
        self.size = width, height
        self.now = self.engine.react.last

    def run(self, seconds=1.0, *, rate=12, state=None, **extra):
        react = self.engine.react
        if state:
            react.set(state)
            react.since = self.now
        out = ""
        for _ in range(round(seconds * rate)):
            self.now += 1 / rate
            out = self.engine.draw(1, 1, *self.size, now=self.now, force=True, **extra)
        return out

    @property
    def scene(self):
        return self.engine.scene

    @property
    def memory(self):
        return self.engine.react.memory


def brightness(cells):
    return sum(sum(cell_color.split(c >> 32)) for c in cells) / max(1, len(cells))


class CellTests(unittest.TestCase):
    def test_glyph_tables_match_and_ascii_is_plain(self):
        self.assertEqual(len(cell_color.GLYPHS), len(cell_color.ASCII))
        self.assertEqual(len(set(cell_color.GLYPHS)), len(cell_color.GLYPHS))
        self.assertTrue(cell_color.ASCII.isascii())
        self.assertLess(len(cell_color.GLYPHS), 256)

    def test_encode_emits_only_changes_and_keeps_text(self):
        a, b = (cell_color.pack(0xFFFFFF, c) for c in (0x101010, 0x202020))
        front, back = [a] * 12, [a] * 12
        call = (4, 3, 5, "truecolor", False)
        self.assertEqual(cell_color.encode(front, back, *call), [])
        back[6] = b
        back[7] = -2
        out = "".join(cell_color.encode(front, back, *call))
        self.assertEqual(out.count("H"), 1)
        self.assertIn("\033[4;7H", out)
        self.assertIn("48;2;32;32;32", out)

    def test_mix_ends(self):
        self.assertEqual(cell_color.mix(0x102030, 0xFFFFFF, 0), 0x102030)
        self.assertEqual(cell_color.mix(0x102030, 0xFFFFFF, 16), 0xFFFFFF)


class LightTests(unittest.TestCase):
    def test_full_cycle_is_continuous(self):
        last = winter_light.daylight(0)
        for i in range(1, 24 * 60 + 1):
            now = winter_light.daylight(i / 60 % 24)
            for a, b in zip(last[:5], now[:5]):
                self.assertLess(max(abs(x - y) for x, y in zip(a, b)), 9)
            last = now

    def test_weather_moves_gradually(self):
        view = Clocked(winter_weather="Clear Sky")
        view.run(0.5)
        before = list(view.memory.climate.levels)
        view.engine.options["winter_weather"] = "Blizzard"
        view.run(0.25)
        soon = list(view.memory.climate.levels)
        view.run(40, rate=6)
        late = list(view.memory.climate.levels)
        self.assertLess(abs(soon[0] - before[0]), 0.25)
        self.assertAlmostEqual(late[0], winter_light.WEATHER["Blizzard"][0], delta=0.1)

    def test_dynamic_weather_changes_only_when_enabled(self):
        for dynamic in (False, True):
            climate = winter_light.Climate()
            opts = options(winter_dynamic=dynamic, winter_weather="Clear Sky")
            # Clear Sky may legitimately select itself for multiple spells.
            # Control the draw, but exercise the actual timer and easing.
            with patch.object(climate.rng, "choice", return_value="Light Snow") as draw:
                for _ in range(winter_light.SPELL * 4 - 1):
                    climate.step(0.25, opts, still=False)
                draw.assert_not_called()
                self.assertEqual(climate.levels[0], 0)
                climate.step(0.25, opts, still=False)
                if dynamic:
                    draw.assert_called_once_with(winter_light.NEXT["Clear Sky"])
                    self.assertIn(climate.sky, draw.call_args.args[0])
                    self.assertGreater(climate.levels[0], 0)
                    self.assertLess(
                        climate.levels[0], winter_light.WEATHER["Light Snow"][0]
                    )
                else:
                    draw.assert_not_called()
                    self.assertEqual(climate.sky, "Clear Sky")
                    self.assertEqual(climate.levels[0], 0)

    def test_accelerated_day_takes_the_chosen_time(self):
        climate = winter_light.Climate()
        opts = options(winter_time="accelerated", winter_cycle=1)
        climate.step(0.01, opts, still=False)
        hours = 0
        last = climate.hour
        for _ in range(600):
            climate.step(0.1, opts, still=False)
            hours += (climate.hour - last) % 24
            last = climate.hour
        self.assertAlmostEqual(hours, 24, delta=0.5)

    def test_real_time_uses_the_local_clock(self):
        climate = winter_light.Climate()
        with patch(
            "continuum_code.worlds.winter.winter_light.local_hour", return_value=9.5
        ):
            climate.step(0.01, options(winter_time="real"), still=False)
        self.assertAlmostEqual(climate.hour, 9.5, delta=0.1)


class SceneTests(unittest.TestCase):
    def test_every_size_and_mode_is_bounded(self):
        for size in (
            (1, 1),
            (24, 4),
            (32, 9),
            (60, 15),
            (80, 24),
            (165, 44),
            (262, 64),
        ):
            for color in ("truecolor", "256", "16", "mono"):
                view = Clocked(*size, color=color, ascii=color == "mono")
                out = view.run(0.25, inset=min(8, size[1] // 3))
                self.assertEqual(len(view.engine.front), size[0] * size[1])
                for y, x in re.findall(r"\033\[(\d+);(\d+)H", out):
                    self.assertTrue(1 <= int(y) <= size[1] and 1 <= int(x) <= size[0])
                self.assertNotIn("\n", out)
                if color == "mono":
                    self.assertTrue(out.isascii())
                if color in ("mono", "16"):
                    self.assertNotIn("48;2;", out)

    def test_landscape_covers_the_whole_region(self):
        view = Clocked(150, 40)
        first = view.run(0.1, rate=10)
        self.assertGreater(first.count("48;2;"), 500)
        scene = view.scene
        self.assertFalse(any(c < 0 for c in view.engine.front))
        self.assertTrue(scene.lake and scene.chimney and scene.panes and scene.bulbs)
        left = [n for n in range(len(scene.paper)) if n % 150 < 4]
        self.assertTrue(any(scene.near[n] == 3 for n in left))

    def test_hour_recolors_scenery_without_moving_snow(self):
        view = Clocked(winter_hour=12)
        view.run(1)
        noon = brightness(view.engine.front)
        flakes = view.memory.flakes
        marks = [id(f) for f in flakes]
        paint = view.scene
        view.engine.options["winter_hour"] = 0
        view.run(20, rate=5)
        self.assertIs(view.scene, paint)
        self.assertIs(view.memory.flakes, flakes)
        self.assertGreater(len(set(marks) & {id(f) for f in flakes}), len(marks) * 0.9)
        self.assertLess(brightness(view.engine.front), noon * 0.5)

    def test_snow_survives_resize_and_new_options(self):
        view = Clocked()
        view.run(1)
        flakes = view.memory.flakes
        before = {id(f): f[1] for f in flakes}
        view.size = 90, 28
        view.run(0.1, rate=10)
        self.assertIs(view.memory.flakes, flakes)
        view.engine = Engine(options(winter_wind=2.0), view.engine.react)
        view.run(0.1, rate=10)
        moved = [abs(before[id(f)] - f[1]) for f in flakes if id(f) in before]
        self.assertGreater(len(moved), 10)
        self.assertLess(sorted(moved)[len(moved) // 2], 0.1)

    def test_snow_layers_limits_and_density(self):
        counts = []
        for density in (0.0, 0.5, 2.0):
            view = Clocked(262, 64, winter_snow=density, winter_weather="Blizzard")
            view.run(1)
            counts.append(len(view.memory.flakes))
        self.assertEqual(counts[0], 0)
        self.assertLess(counts[1], counts[2])
        self.assertLessEqual(counts[2], FLAKES)
        flakes = view.memory.flakes
        self.assertEqual({f[2] for f in flakes}, {0, 1, 2})
        near = [f[3] for f in flakes if f[2] == 2]
        far = [f[3] for f in flakes if f[2] == 0]
        self.assertGreater(min(near), max(far))

    def test_smoke_leaves_from_the_chimney(self):
        view = Clocked(150, 40, winter_snow=0.0, winter_wind=0.0)
        plain = Clocked(150, 40, winter_snow=0.0, winter_wind=0.0, winter_smoke=False)
        view.run(1)
        plain.run(1)
        x, y, _ = view.scene.chimney
        rows = {
            (n // 150, n % 150)
            for n, (a, b) in enumerate(zip(view.engine.front, plain.engine.front))
            if a != b
        }
        self.assertTrue(rows)
        self.assertLessEqual(max(r for r, _ in rows), int(y) + 1)
        low = [c for r, c in rows if r >= y - 2]
        self.assertTrue(low and all(abs(c - x) < 5 for c in low))

    def test_clouds_and_reflections_follow_the_sky(self):
        view = Clocked(150, 40, winter_snow=0.0, winter_wind=2.0)
        view.run(0.5)
        cells = [n for _, row in view.scene.lake for n, _ in row]
        sky = [n for n, _, _ in view.scene.sky_cells]
        before = [view.scene.base[n] for n in sky], [view.scene.base[n] for n in cells]
        view.run(6)
        self.assertNotEqual(before[0], [view.scene.base[n] for n in sky])
        self.assertNotEqual(before[1], [view.scene.base[n] for n in cells])
        still = Clocked(150, 40, winter_reflections=False)
        still.run(0.5)
        self.assertEqual(
            len(
                {
                    still.scene.base[n] >> 32
                    for n in cells
                    if still.scene.paper[n] == LAKE
                }
            ),
            1,
        )

    def test_lights_and_meteors_follow_their_switches(self):
        on, off = Clocked(150, 40), Clocked(150, 40, winter_lights=False)
        on.run(0.5)
        off.run(0.5)
        lamps = [n for n, *_ in on.scene.bulbs]
        self.assertGreater(
            brightness([on.engine.front[n] for n in lamps]),
            brightness([off.engine.front[n] for n in lamps]),
        )
        for enabled in (True, False):
            view = Clocked(150, 40, winter_meteors=enabled)
            view.run(0.2)
            view.run(0.2, state="SUCCESS")
            self.assertEqual(view.memory.meteor is not None, enabled)

    def test_reactions_use_real_states(self):
        view = Clocked(150, 40, winter_snow=0.0)
        view.run(1)
        panes = [n for n, *_ in view.scene.panes]

        def windows():
            return brightness([view.engine.front[n] for n in panes])

        idle, memory = windows(), view.memory
        view.run(2, state="THINKING")
        self.assertGreater(windows(), idle)
        self.assertGreater(memory.draft, 1.1)
        thinking = memory.draft
        view.run(2, state="EXECUTING")
        self.assertGreater(memory.draft, thinking)
        self.assertGreater(memory.lights, 1.5)
        view.run(1, state="WAITING FOR APPROVAL")
        self.assertGreater(memory.amber, 0.8)
        view.run(0.25, state="ERROR")
        self.assertGreater(memory.flicker, 0.12)
        view.run(8, state="CANCELLED")
        self.assertEqual(view.engine.react.state, "IDLE")
        self.assertAlmostEqual(memory.glow, 1, delta=0.05)
        self.assertLess(memory.amber, 0.01)
        view.engine.react.set("STREAMING")
        self.assertEqual(view.engine.draw(1, 1, 150, 40, force=True), "")

    def test_reactive_effects_can_be_disabled(self):
        view = Clocked(150, 40, reactive=False)
        view.run(1.5, state="WAITING FOR APPROVAL")
        self.assertLess(view.memory.amber, 0.01)

    def test_text_stays_opaque_and_scene_recedes_in_chat(self):
        view = Clocked(120, 34)
        view.run(0.5)
        welcome = brightness(view.engine.front)
        lines = {5: (11, "  message  ", "ffffff")}
        out = view.run(0.5, rate=2, chat=True, lines=lines, clip=(0, 4))
        self.assertIn("  message  ", out)
        front = view.engine.front
        self.assertEqual(front[5 * 120 : 5 * 120 + 11], [-2] * 11)
        self.assertEqual(front[-4 * 120 :], [-2] * 480)
        self.assertLess(brightness([c for c in front if c >= 0]), welcome * 0.75)

    def test_still_scene_and_idle_cost(self):
        view = Clocked(motion=False)
        view.run(0.2)
        self.assertEqual(view.run(1), "")
        view = Clocked(165, 44)
        view.run(0.5)
        start = view.engine.bytes, view.engine.frames, view.engine.elapsed
        view.run(3)
        frames = view.engine.frames - start[1]
        self.assertLess((view.engine.bytes - start[0]) / frames, 30000)
        self.assertLess((view.engine.elapsed - start[2]) / frames, 0.03)

    def test_long_pause_does_not_jump(self):
        view = Clocked()
        view.run(1)
        clock = view.memory.clock
        view.now += 3600
        view.run(0.1, rate=10)
        self.assertLess(view.memory.clock - clock, 0.5)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.realpath(tmp.name)
        env = patch.dict(os.environ, CONTINUUM_HOME=os.path.join(self.folder, "state"))
        env.start()
        self.addCleanup(env.stop)
        work = os.path.join(self.folder, "work")
        os.mkdir(work)
        self.app = Session(Path(work))
        self.addCleanup(self.app.store.db.close)
        self.enterContext(redirect_stdout(io.StringIO()))
        self.prefs = self.app.preferences
        self.path = self.prefs.paths["global"]

    def test_worlds_and_values_are_valid(self):
        self.assertEqual(list(THEMES)[:4], ["TON 618", WINTER, "Milky Way", WR124])
        self.assertFalse(getattr(THEMES["TON 618"], "direct", False))
        self.assertTrue(WinterWonderland.direct and SKY != LAKE)
        for name, value in DEFAULTS.items():
            if name.startswith("winter_"):
                self.assertIn(value, VALUES[name])

    def test_theme_switches_and_persists(self):
        self.app.command("/theme winter wonderland")
        self.assertEqual(json.loads(self.path.read_text())["version"], 5)
        self.assertEqual(Preferences(self.app.store).options["theme"], WINTER)
        self.app.command("/theme Original Continuum")
        self.assertEqual(self.prefs.options["theme"], "Original")
        self.app.command("/theme TON 618")
        self.assertEqual(json.loads(self.path.read_text())["version"], 2)

    def test_format_is_raised_only_when_needed(self):
        self.assertEqual(version({"theme": "TON 618"}), 2)
        self.assertEqual(version({"fps": 10, "workers": "auto"}), 4)
        self.assertEqual(version({"winter_smoke": False}), 5)
        self.path.write_text('{"version":99,"values":{}}')
        with self.assertRaises(Unsupported):
            read(self.path)

    def test_selector_previews_before_saving(self):
        with patch(
            "continuum_code.terminal.settings.simple", return_value="close"
        ) as shown:
            self.app.command("/theme")
        menu = shown.call_args.args[0]
        self.assertEqual(menu.page, "PATCHDAWN WORLDS")
        labels = [row[1] for row in menu.rows()]
        titles = [WINTER, "Milky Way — Galactic Panorama", TITLE]
        self.assertEqual(labels[:4], ["TON 618", *titles])
        self.assertEqual(labels[-1], "Original PatchDawn")
        menu.handle("\033[B")
        self.assertEqual(menu.shown(menu.rows()[menu.row][0])["theme"], WINTER)
        self.assertEqual(self.prefs.options["theme"], "TON 618")
        menu.handle("\r")
        self.assertEqual(self.prefs.options["theme"], WINTER)
        self.assertEqual(menu.value("world:" + WINTER), "active")
        self.assertEqual(menu.handle("\033"), "close")

    def test_every_winter_setting_changes_and_saves(self):
        menu = settings.Menu(self.app, "Appearance")
        menu.row = next(i for i, r in enumerate(menu.rows()) if r[0] == "winter")
        menu.handle("\r")
        self.assertEqual(menu.page, WINTER)
        names = [row[0] for row in menu.rows()]
        self.assertEqual(len(names), 18)
        self.assertEqual(
            {n for n in names if n.startswith("winter_")},
            {n for n in DEFAULTS if n.startswith("winter_")},
        )
        for i, name in enumerate(names):
            menu.row = i
            before = self.prefs.options[name]
            menu.handle("\r")
            self.assertNotEqual(self.prefs.options[name], before)
        self.assertEqual(set(read(self.path)), set(names))
        self.assertIsNone(menu.handle("\033"))
        self.assertEqual(menu.rows()[menu.row][0], "winter")
        self.assertEqual(menu.handle("\033"), "close")

    def test_search_finds_winter_rows(self):
        menu = settings.Menu(self.app, "General")
        for k in "/smoke":
            menu.handle(k)
        self.assertEqual([r[0] for r in menu.rows()], ["winter_smoke"])

    def test_header_names_the_active_world(self):
        for theme, title in (
            ("TON 618", "[ TON 618 ]"),
            (WINTER, "[ WINTER WONDERLAND ]"),
        ):
            text, _ = sky_ui.header(
                165, 44, self.app.model, 5, "truecolor", False, theme
            )
            self.assertIn(title, text)


class CostTests(unittest.TestCase):
    def test_buffers_are_reused(self):
        view = Clocked()
        view.run(0.5)
        ids = {id(view.engine.front), id(view.engine.back)}
        view.run(1)
        self.assertEqual({id(view.engine.front), id(view.engine.back)}, ids)

    def test_reaction_is_light_to_create(self):
        start = time.perf_counter()
        for _ in range(100):
            Reaction()
        self.assertLess(time.perf_counter() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
