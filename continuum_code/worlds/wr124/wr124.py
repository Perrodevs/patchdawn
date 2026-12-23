"""WR 124, Stellar Genesis. A living nebula around a Wolf-Rayet star.

Gas is integrated front to back through a few curved sheets of noise, each with
its own depth, dust and flow. A cell keeps a tone index instead of a color, so
light, mood and energy waves recolor the gas without sampling it again. Only a
scattered share of the cells is sampled per frame. The view evolves slowly, so
the refresh is not visible. This is an artistic scene, not a physical model.
"""

import math
import random
import time

from continuum_code.worlds.engine.cell_color import GLYPH, mix, pack, rgb24
from continuum_code.worlds.wr124.stellar_field import ramp, textures, to_lab, to_rgb

THEME = "wr124-stellar-genesis"
TITLE = "WR 124 — Stellar Genesis"
# Braille bit and ordered threshold for the eight points of a cell.
POINTS = tuple(
    (dx, dy, bit, level)
    for dx, dy, bit, level in (
        (-0.25, -0.375, 1, 0.03),
        (0.25, -0.375, 8, 0.52),
        (-0.25, -0.125, 2, 0.77),
        (0.25, -0.125, 16, 0.27),
        (-0.25, 0.125, 4, 0.15),
        (0.25, 0.125, 32, 0.64),
        (-0.25, 0.375, 64, 0.9),
        (0.25, 0.375, 128, 0.4),
    )
)


def _screens(count=64):
    """Stable thresholds without a repeating grid. Each cell keeps one set."""
    rng = random.Random(67)
    out = []
    for _ in range(count):
        cuts = [(i + rng.uniform(0.15, 0.95)) / 8 for i in range(8)]
        # Alternate columns while filling, so few points never form a clump.
        first, second = cuts[0::2], cuts[1::2]
        rng.shuffle(first)
        rng.shuffle(second)
        if rng.random() < 0.5:
            first, second = second, first
        left, right = iter(first), iter(second)
        out.append(
            tuple(
                (dx, dy, bit, next(left) if dx < 0 else next(right))
                for dx, dy, bit, _ in POINTS
            )
        )
    return out


SCREENS = _screens()
DOTS, SHADES = 1 << 56, 2 << 56
DENSITY = " .,:;~-=+*#%@"

# Sheets of gas, seconds for a full refresh, wind grains and sampled detail.
QUALITY = {
    "minimal": (1, 2.4, 24, 1),
    "balanced": (2, 2.2, 80, 1),
    "cinematic": (3, 1.8, 140, 2),
    "ultra": (4, 1.6, 220, 3),
}
# depth, noise offset, share of light, hue bias
SHEETS = (
    (0.0, 0, 1.0, 0.0),
    (-0.5, 71, 0.8, 0.12),
    (0.55, 139, 0.75, -0.1),
    (-0.95, 203, 0.55, 0.2),
)
HUES = 16
# From the star outward.
PALETTES = {
    "serenity": ("fff0d8", "f0c890", "e5a06a", "e07fae", "b0479a", "773b9c", "4b2a78"),
    "awakening": ("fff8f0", "ffe4b0", "f5c274", "e0965a", "c27090", "8a4a94", "4e2c70"),
    "eruption": ("f4faff", "c4dfff", "8fb8ff", "5f8cff", "5a68e8", "6048b8", "382c7c"),
    "bloom": ("fffaf0", "fff0c8", "ffdc94", "f0bc68", "e0a070", "b8709a", "5a387c"),
    "crimson": ("ffe4d8", "ffa890", "f0604c", "d0384a", "a02a50", "702450", "3c1c44"),
    "amber": ("ffe8c0", "ffc060", "f09838", "cc7440", "a04c74", "6c3884", "3c2464"),
}
HARMONY = {name: ramp(stops, HUES) for name, stops in PALETTES.items()}
# palette, light, core, flow, wind
MOODS = {
    "IDLE": ("serenity", 1.0, 1.0, 1.0, 1.0),
    "THINKING": ("awakening", 1.16, 1.35, 1.6, 1.5),
    "EXECUTING": ("eruption", 1.2, 1.3, 2.3, 2.4),
    "STREAMING": ("serenity", 0.75, 0.85, 0.5, 0.5),
    "WAITING FOR APPROVAL": ("amber", 0.85, 1.0, 0.6, 0.6),
    "SUCCESS": ("bloom", 1.3, 1.5, 1.4, 1.5),
    "ERROR": ("crimson", 0.9, 0.85, 1.8, 0.8),
    "CANCELLED": ("serenity", 0.85, 0.85, 0.4, 0.4),
}
STARS = (0xC4DFFF, 0xFFF8F0, 0x729BFF, 0xF5DCC2, 0xE5B779)


class Memory:
    """Motion and mood that outlive a resize, a new option or another theme."""

    def __init__(self):
        self.rng = random.Random()
        self.clock = self.flow = self.angle = self.travel = 0.0
        self.weights = {name: float(name == "serenity") for name in PALETTES}
        self.light = self.core = self.pace = self.wind = 1.0
        self.hush = 0.0
        self.replies = None
        self.pulses = []
        self.rest = 0.0
        self.grains = []
        self.state = "IDLE"


class StellarGenesis:
    direct = True

    def __init__(self, width, height, options, inset=0, aspect=2.04):
        self.w, self.h = width, height
        self.inset = min(inset, max(0, height - 4))
        self.aspect = aspect
        self.mode = "truecolor"
        self.react = None
        sheets, self.period, self.grain_cap, self.detail = QUALITY[
            options["wr124_quality"]
        ]
        self.sheets = SHEETS[:sheets]
        self.style = options["wr124_glyphs"]
        if options["ascii"] or options["wr124_quality"] == "minimal":
            self.style = "ascii"
        self.cloud, self.ridge, self.fine = textures(options["wr124_seed"])
        size = width * height
        self.ink = bytearray(size)
        self.paper = bytearray(size)
        self.mark = [0] * size
        self.reach = bytearray(size)
        rng = random.Random(options["wr124_seed"])
        # A shuffled order spreads the refresh so no edge is ever visible.
        self.order = list(range(size))
        rng.shuffle(self.order)
        self.screen = [rng.randrange(64) for _ in range(size)]
        self.cursor = 0
        self.cost = 6e-6
        self.fresh = True
        self.look = None
        self.placed = None
        self._field(rng, options)

    def bind(self, react, mode):
        if not hasattr(react, "stellar"):
            react.stellar = Memory()
        self.react, self.memory, self.mode = react, react.stellar, mode
        if self.memory.replies is None:
            self.memory.replies = react.replies

    def advance(self, dt, still):
        # A long pause resumes where it stopped instead of jumping ahead.
        self.dt, self.still = 0 if still else max(0.0, min(0.25, dt)), still

    def _field(self, rng, options):
        """Fixed stars in three depths, with a few loose clusters."""
        amount = options["wr124_stars"]
        count = min(620, int(self.w * self.h / 26 * amount))
        hubs = [(rng.random(), rng.random()) for _ in range(5)]
        self.stars = []
        for _ in range(count):
            x, y = rng.random(), rng.random()
            if rng.random() < 0.24:
                hx, hy = rng.choice(hubs)
                x = (hx + rng.gauss(0, 0.035)) % 1
                y = (hy + rng.gauss(0, 0.06)) % 1
            size = rng.random() ** 3.2
            tint = rng.choices(STARS, (4, 5, 3, 3, 2))[0]
            depth = 0.3 + 0.7 * rng.random()
            self.stars.append((x, y, depth, size, tint, rng.random() * math.tau))

    # Geometry. The star sits at the origin and the gas radius is near one.

    def _place(self, progress, options):
        m = self.memory
        mode = options["wr124_camera"]
        view = self.h - self.inset * (1 - progress)
        wide = self.w >= 110
        cx = 0.5 + ((0.72 if wide else 0.6) - 0.5) * progress
        cy = (self.h + self.inset * (1 - progress)) / 2
        zoom = options["wr124_scale"]
        yaw = pitch = 0.0
        t = m.angle
        if mode == "orbit":
            yaw, pitch = 0.62 * math.sin(t * 0.05), 0.34 * math.sin(t * 0.033 + 1)
        elif mode == "drift":
            cx += 0.035 * math.sin(t * 0.041)
            cy += view * 0.035 * math.sin(t * 0.029 + 2)
            yaw, pitch = 0.9 * math.sin(t * 0.041), 0.5 * math.sin(t * 0.029 + 2)
        elif mode == "deep":
            zoom *= 1.22 - 0.22 * math.cos(t * 0.035)
            yaw = 0.25 * math.sin(t * 0.02)
        elif mode == "manual":
            cx += options["wr124_x"] * 0.3
            cy += view * options["wr124_y"] * 0.3
            pitch = options["wr124_tilt"] / 60
        if not options["wr124_parallax"]:
            yaw *= 0.0 if mode != "orbit" else 0.35
            pitch *= 0.35 if mode != "manual" else 1
        zoom *= 1 - 0.08 * progress
        # A wide window stretches the gas, but never into a flat band.
        stretch = max(1.0, min(1.75, self.w / (self.aspect * max(1, view)) * 0.72))
        self.sy = max(2.0, view * 0.56 * zoom)
        self.sx = self.sy * self.aspect * stretch
        self.cx, self.cy = self.w * cx, cy
        self.yaw, self.pitch = yaw, pitch
        self.near = self.sy / 18

    def _follow(self):
        """Carry the developed gas along when the camera moves a whole cell."""
        cx, cy, sx, sy = self.held
        if max(abs(cx - self.cx), abs(cy - self.cy), abs(sy - self.sy)) < 1:
            return
        w, h = self.w, self.h
        self.held = self.cx, self.cy, self.sx, self.sy
        across, down = sx / self.sx, sy / self.sy
        # Cell w of a padded row is empty: it feeds columns that come into view.
        cols = [math.floor((x + 0.5 - self.cx) * across + cx) for x in range(w)]
        cols = [c if 0 <= c < w else w for c in cols]
        rows = [math.floor((y + 0.5 - self.cy) * down + cy) for y in range(h)]
        for name in ("ink", "paper", "mark", "reach"):
            old = getattr(self, name)
            blank = 63 if name == "reach" else 0
            new = []
            for y in rows:
                if 0 <= y < h:
                    line = [*old[y * w : y * w + w], blank]
                    new += [line[c] for c in cols]
                else:
                    new += [blank] * w
            setattr(self, name, new if name == "mark" else bytearray(new))

    def _develop(self, cells, options):
        """Integrate gas and dust through every sheet for some cells."""
        cloud, ridge, fine = self.cloud, self.ridge, self.fine
        w, sx, sy, cx, cy = self.w, self.sx, self.sy, self.cx - 0.5, self.cy - 0.5
        ink, paper, mark, reach = self.ink, self.paper, self.mark, self.reach
        m = self.memory
        flow = m.flow
        yaw, pitch = self.yaw * 0.3, self.pitch * 0.3
        squash = 1 + 0.35 * self.pitch * self.pitch
        turb = 0.34 * options["wr124_turbulence"]
        dust = options["wr124_dust"]
        thick = options["wr124_density"]
        crisp = options["wr124_filaments"]
        sheets = self.sheets
        screen = self.screen
        gain = 2.1 * thick / (0.45 + 0.55 * sum(s[2] for s in sheets))
        braille = self.style == "braille"
        marks = [GLYPH[c] for c in DENSITY]
        # Whole turns keep the angular texture seamless.
        turns = max(1, round(sy / 15))
        detail = self.detail
        atan2, sqrt, log, exp = math.atan2, math.sqrt, math.log, math.exp
        drift = flow * 0.9
        churn = flow * 0.55
        stream = flow * 5
        for n in cells:
            x0 = (n % w - cx) / sx
            y0 = (n // w - cy) / sy * squash
            far = x0 * x0 + y0 * y0
            if far > 2.4:
                ink[n] = paper[n] = mark[n] = 0
                reach[n] = 63
                continue
            clear = 1.0
            glow = haze = tint = best = 0.0
            pick = None
            for z, off, share, bias in sheets:
                # Sheets bulge toward the viewer, so an orbit slides their
                # center more than their rim.
                k = z * (1.15 - 0.45 * far)
                x = x0 + k * yaw
                y = y0 + k * pitch
                i = int(x * 52 + drift + off) & 255
                j = int(y * 52 - churn + off) & 255
                x += (cloud[j << 8 | i] - 0.5) * turb
                y += (cloud[i << 8 | (j + 97) & 255] - 0.5) * turb
                r = sqrt(x * x + y * y) + 1e-4
                turn = atan2(y, x) * 40.7437 + off
                th = int(turn) & 255
                # The outline of the shell is different in every direction.
                edge = 0.62 + 0.8 * cloud[(off + 31 & 255) << 8 | th]
                body = (edge - r) * 2.3
                if body <= 0:
                    continue
                if body > 1:
                    body = 1.0
                body *= body * (3 - 2 * body)
                lr = log(r + 0.05)
                # Turned samples hide the square lattice of the noise.
                i = int(x * 66 + y * 37 + off) & 255
                j = int(y * 66 - x * 37) & 255
                gas = cloud[j << 8 | i]
                hollow = (
                    cloud[(j * 2 + i + 60 & 255) << 8 | i * 2 - j + 9 & 255] - 0.18
                ) * 2.4
                if hollow < 0.05:
                    hollow = 0.05
                elif hollow > 1:
                    hollow = 1.0
                streak = ridge[
                    (int(lr * 15 - flow * 0.3 + off) & 255) << 8 | th * 3 & 255
                ]
                arc = ridge[
                    (int(r * 150 + gas * 44 + off) & 255) << 8 | (th + off) & 255
                ]
                current = cloud[(int(lr * 62 - stream) & 255) << 8 | th * 3 & 255]
                if dust:
                    soot = cloud[
                        (int(y * 80 + x * 56 + 40 + churn) & 255) << 8
                        | int(x * 80 - y * 56 - off) & 255
                    ]
                    lane = ridge[(int(lr * 40 + 90) & 255) << 8 | (th + 120) & 255]
                    soot = (soot * 0.6 + lane * 0.55 - 0.52) * 3.6 * dust
                    if soot > 0:
                        clear *= 1 - min(0.88, soot) * min(1.0, r * 3.2)
                body *= hollow
                light = share * clear / (0.24 + 1.75 * r + 0.6 * r * r)
                thread = streak * streak * 1.25 + arc * arc * gas * 0.8
                d = body * (gas * 0.3 + thread * (0.55 + 0.9 * current))
                e = d * light
                glow += e
                haze += body * light * (0.25 + gas * 0.75)
                tint += e * (
                    r * 0.98 + (gas - 0.5) * 0.55 + (streak - 0.4) * -0.22 + bias
                )
                if e > best:
                    best = e
                    pick = x, y, r, turn, lr, d
                clear *= 1 - 0.42 * min(1, d)
            if glow < 0.012:
                ink[n] = paper[n] = mark[n] = 0
                reach[n] = min(63, int(sqrt(far) * 40))
                continue
            x, y, r, turn, lr, d = pick
            level = 1 - exp(-glow * gain)
            hue = int(tint / glow * 13.5)
            hue = 0 if hue < 0 else 15 if hue > 15 else hue
            # Dense gas slows a wave, which bends its front around filaments.
            front = int((r + d * 0.16) * 40)
            reach[n] = 63 if front > 63 else front
            back = 1 - exp(-haze * 0.62 * thick)
            shade = int(back * 14 + screen[n] / 64)
            paper[n] = hue << 4 | (15 if shade > 15 else shade)
            tone = int(3 + level * 14 + screen[n] / 80)
            ink[n] = hue << 4 | (15 if tone > 15 else tone)
            if braille:
                # Follow the polar gradient, so points line up along filaments.
                a = 40.7437 * turns / (r * r)
                ux, uy = -y * a / sx, x * a / sy
                b = 9 / ((r + 0.05) * r)
                vx, vy = x * b / sx, y * b / sy
                u, v = turn * turns, lr * 9 - flow * 0.3
                grain = level * 3.1 * crisp
                shape = level * (0.85 - 0.66 * crisp)
                points = SCREENS[screen[n]]
                bits = 0
                if detail > 2:
                    for dx, dy, bit, cut in points:
                        p = u + ux * dx + uy * dy
                        q = v + vx * dx + vy * dy
                        f = fine[(int(q) & 255) << 8 | int(p) & 255]
                        g = ridge[(int(q * 2 + 77) & 255) << 8 | int(p + q) & 255]
                        if shape + grain * (f * f * f * 0.85 + g * g * g * 0.6) > cut:
                            bits |= bit
                else:
                    for dx, dy, bit, cut in points:
                        q = int(v + vx * dx + vy * dy) & 255
                        f = fine[q << 8 | int(u + ux * dx + uy * dy) & 255]
                        if shape + grain * f * f * f > cut:
                            bits |= bit
                mark[n] = DOTS | bits if bits else 0
            else:
                f = fine[(int(lr * 24) & 255) << 8 | int(turn * turns) & 255]
                value = level * (1.12 - 0.62 * crisp + 1.35 * crisp * f)
                if self.style == "blocks":
                    step = int(value * 4.6)
                    mark[n] = SHADES | min(4, step) if step > 0 else 0
                else:
                    step = int(value * 13.5)
                    mark[n] = marks[12 if step > 12 else step]

    # Light. Tone tables hold every color the gas can take this frame.

    def _tables(self, gain, saturation):
        m = self.memory
        weights = [(HARMONY[k], v) for k, v in m.weights.items() if v > 0.004]
        total = sum(v for _, v in weights)
        hues = [
            tuple(sum(p[i][c] * v for p, v in weights) / total for c in range(3))
            for i in range(HUES)
        ]
        cool = to_lab("c4dfff" if m.weights["eruption"] > 0.4 else "fff0d8")
        inks, papers = [], []
        # Match the paper the rest of the interface uses in each color mode.
        space = (3, 2, 8) if self.mode == "truecolor" else (0, 0, 0)
        for light, a, b in hues:
            for i in range(16):
                t = i / 15
                # Shadows keep some color. The brightest tones approach white.
                rise = 0.17 + (light * 1.02 - 0.17) * t**0.82
                chroma = saturation * (0.45 + 0.75 * t) * (1 - 0.3 * max(0, t - 0.7))
                heat = max(0.0, t - 0.8) * 1.5
                lab = (
                    rise + (cool[0] - rise) * heat,
                    a * chroma + (cool[1] - a * chroma) * heat,
                    b * chroma + (cool[2] - b * chroma) * heat,
                )
                inks.append(tuple(v * gain for v in to_rgb(*lab)))
                deep = 0.12 + light * 0.52 * t**0.9
                rgb = to_rgb(
                    deep, (a * 0.62 * t + 0.011) * saturation, b * saturation * 0.62 * t
                )
                papers.append(
                    space
                    if not i
                    else tuple(max(s, v * gain) for s, v in zip(space, rgb))
                )
        self.inks = [[rgb24(c) << 8 for c in inks]]
        self.papers = [[rgb24(c) << 32 for c in papers]]
        # Energy waves reuse the same gas with five extra strengths of light.
        crest = to_rgb(*(lambda c: (0.93, c[1] * 0.9, c[2] * 0.9))(hues[4]))
        for part in (0.12, 0.24, 0.37, 0.51, 0.66):
            hot = [
                tuple(
                    v + (c * gain - v) * part * (0.25 + 0.75 * (i & 15) / 15)
                    for v, c in zip(ink, crest)
                )
                for i, ink in enumerate(inks)
            ]
            warm = [
                tuple(
                    v + (c * gain - v) * part * 0.34 * (i & 15) / 15
                    for v, c in zip(sheet, crest)
                )
                for i, sheet in enumerate(papers)
            ]
            self.inks.append([rgb24(c) << 8 for c in hot])
            self.papers.append([rgb24(c) << 32 for c in warm])
        self.crest = crest
        self.white = rgb24([v * min(1, 0.35 + 0.75 * gain) for v in to_rgb(*hues[0])])
        self.halo = rgb24([v * min(1, 0.3 + 0.75 * gain) for v in to_rgb(*hues[2])])

    # Reactions follow the state set by the harness and are always eased.

    def _feel(self, dt, options):
        m = self.memory
        react = self.react
        reactive = options["reactive"]
        state = react.state if reactive else "IDLE"
        if react.replies != m.replies:
            # Drawing pauses while a reply is written. Stay quiet afterwards.
            m.replies = react.replies
            m.hush = 1.0 if reactive else 0.0
        m.rest -= dt
        changed = state != m.state
        m.state = state
        every = {"THINKING": 3.4, "EXECUTING": 1.7, "WAITING FOR APPROVAL": 4.5}.get(
            state
        )
        if options["wr124_pulses"] and not self.still:
            if changed and state in ("EXECUTING", "SUCCESS", "ERROR"):
                # Grouped calls share a wave instead of stacking flashes.
                if m.rest < (0.6 if state == "EXECUTING" else 3.4):
                    self._pulse({"SUCCESS": 1.25, "ERROR": 0.8}.get(state, 0.9))
                    m.rest = every or 2.0
            elif every and m.rest <= 0:
                self._pulse({"THINKING": 0.5, "EXECUTING": 0.8}.get(state, 0.4))
                m.rest = every
        if not options["wr124_pulses"]:
            m.pulses.clear()
        speed = 0.34 if state == "CANCELLED" else 0.5
        for pulse in m.pulses:
            pulse[0] += dt * speed * (1.25 - 0.45 * min(1, pulse[0]))
            if state == "CANCELLED":
                pulse[1] *= math.exp(-dt * 2.5)
        m.pulses = [p for p in m.pulses if p[0] < 1.6 and p[1] > 0.03]
        name, light, core, pace, wind = MOODS.get(state, MOODS["IDLE"])
        m.hush *= math.exp(-dt * 0.7)
        light *= 1 - 0.22 * m.hush
        pace *= 1 - 0.5 * m.hush
        rate = {"SUCCESS": 4.5, "ERROR": 5.0, "CANCELLED": 0.8}.get(state, 1.5)
        ease = 1 - math.exp(-dt * rate)
        for key in m.weights:
            m.weights[key] += ((key == name) - m.weights[key]) * ease
        m.light += (light - m.light) * ease
        m.core += (core - m.core) * ease
        m.pace += (pace - m.pace) * ease
        m.wind += (wind - m.wind) * ease
        m.clock += dt
        m.flow += dt * m.pace * options["speed"] * 0.55
        m.angle += dt * options["wr124_camera_speed"]

    def _pulse(self, power):
        pulses = self.memory.pulses
        if len(pulses) >= 3:
            pulses.pop(0)
        pulses.append([0.0, power])

    def _waves(self):
        """Extra light for each radius. None when the gas is undisturbed."""
        pulses = self.memory.pulses
        if not pulses:
            return None
        out = []
        for i in range(64):
            r = i / 40
            value = 0.0
            for age, power in pulses:
                gap = r - age
                # A soft wake follows a steeper front.
                width = 0.07 if gap > 0 else 0.2
                fade = power / (1 + 1.1 * age) * max(0.0, 1 - age / 1.6)
                value += fade * math.exp(-((gap / width) ** 2))
            out.append(min(5, int(value * 6.5)))
        return out if any(out) else None

    def sample(self, buf, clock, power, activity, *, progress=0, options=None, jets=0):
        m = self.memory
        dt = self.dt
        self._feel(dt, options)
        self._place(progress, options)
        bright = options["intensity"]
        calm = options["chat_intensity"] ** 0.6
        gain = (bright + (calm - bright) * progress) * m.light
        look = (
            round(gain * 60),
            options["wr124_saturation"],
            *(round(v * 48) for v in m.weights.values()),
        )
        if look != self.look:
            self.look = look
            self._tables(gain, options["wr124_saturation"])
        self.gain = gain
        size = len(self.order)
        spot = round(self.cx * 2), round(self.cy * 4), round(self.sy * 4)
        moved = spot != self.placed
        if self.fresh:
            self._develop(self.order, options)
            self.fresh = False
            self.held = self.cx, self.cy, self.sx, self.sy
        elif dt:
            self._follow()
            # Refresh by time and stay inside a small budget per frame.
            share = int(size * dt / self.period * (0.6 + 0.4 * m.pace)) + 1
            budget = 0.012 if progress not in (0, 1) else 0.0032
            count = min(size, share if progress in (0, 1) else size)
            count = max(8, min(count, int(budget / self.cost)))
            batch = self.order[self.cursor : self.cursor + count]
            self.cursor += count
            if self.cursor >= size:
                self.cursor = 0
            begin = time.perf_counter()
            self._develop(batch, options)
            spent = (time.perf_counter() - begin) / len(batch)
            self.cost += (spent - self.cost) * 0.1
        waves = self._waves()
        if waves is None:
            inks, papers = self.inks[0], self.papers[0]
            buf[:] = [
                inks[a] | papers[b] | g
                for a, b, g in zip(self.ink, self.paper, self.mark)
            ]
        else:
            inks = [self.inks[s] for s in waves]
            papers = [self.papers[s] for s in waves]
            buf[:] = [
                inks[q][a] | papers[q][b] | g
                for a, b, g, q in zip(self.ink, self.paper, self.mark, self.reach)
            ]
        if options["stars"]:
            self._sky(buf, m, options)
        if options["wr124_wind"]:
            self._wind(buf, dt, m, options)
        if moved:
            self.placed = spot
            self._optics(options)
        self._star(buf, m, options)

    def _sky(self, buf, m, options):
        w, h = self.w, self.h
        paper = self.paper
        ink = self.ink
        braille = self.style == "braille"
        plain = self.style == "ascii"
        yaw = self.yaw * (0.02 if options["wr124_parallax"] else 0)
        pitch = self.pitch * (0.02 if options["wr124_parallax"] else 0)
        glyphs = [GLYPH[c] for c in (".+*" if plain else "·+✦")]
        gain = min(1.0, 0.25 + 0.8 * self.gain)
        clock = m.clock
        for x, y, depth, size, tint, phase in self.stars:
            fx = (x - yaw * depth) % 1 * w
            fy = (y - pitch * depth) % 1 * h
            col, row = int(fx), int(fy)
            n = row * w + col
            veil = paper[n] & 15
            if veil > 5 or ink[n] & 15 > 10 and size < 0.6:
                continue
            pulse = 0.82 + 0.18 * math.sin(phase + clock * (0.35 + size))
            part = int(16 * gain * pulse * (0.3 + 0.7 * size) * (1 - veil * 0.13))
            if part < 2:
                continue
            cell = buf[n]
            under = cell >> 32 & 0xFFFFFF
            color = mix(under, tint, min(16, part))
            if size > 0.5:
                buf[n] = pack(color, under, glyphs[2 if size > 0.72 else 1])
                if size > 0.86 and braille:
                    # Bright stars carry a short, dim cross.
                    for k, bits, ok in (
                        (n - 1, 0x24, col > 0),
                        (n + 1, 0x24, col < w - 1),
                    ):
                        if ok:
                            base = buf[k] >> 32 & 0xFFFFFF
                            buf[k] = pack(mix(base, tint, part // 3), base, bits) | DOTS
            elif braille:
                bit = POINTS[int(fy % 1 * 4) * 2 + int(fx % 1 * 2)][2]
                if not cell & 255:
                    buf[n] = pack(color, under, bit) | DOTS
            elif not cell & 255:
                buf[n] = pack(color, under, glyphs[0])

    def _wind(self, buf, dt, m, options):
        """Grains leave the star, slow down and curl with the gas."""
        rng = m.rng
        cloud = self.cloud
        w, h = self.w, self.h
        want = int(self.grain_cap * options["wr124_wind"] * (0.65 + 0.35 * m.wind))
        want = min(480, int(want * min(1.0, w * h / 6000)))
        grains = m.grains
        if len(grains) < want:
            start = not grains
            for _ in range(want - len(grains) if start else 1 + int(want * dt)):
                grain = self._grain(rng)
                if start:
                    grain[1] = 0.06 + rng.random() * 0.9
                grains.append(grain)
        speed = dt * options["wr124_wind_speed"] * m.wind * 0.075
        swirl = dt * options["wr124_turbulence"] * 1.5 * (0.5 + 0.5 * m.wind)
        tilt = self.yaw * 0.3, self.pitch * 0.3
        inks = self.inks[1]
        braille = self.style == "braille"
        kept = []
        for grain in grains:
            angle, r, pace, z, heat = grain
            c, s = math.cos(angle), math.sin(angle)
            x, y = c * r, s * r
            i, j = int(x * 90 + z * 40 + m.flow) & 255, int(y * 90) & 255
            # The curl of a scalar field never piles grains into one point.
            here = cloud[j << 8 | i]
            gx = cloud[j << 8 | (i + 3) & 255] - here
            gy = cloud[(j + 3 & 255) << 8 | i] - here
            angle += swirl * (gx * s * 3 + gy * c * 3) / (0.25 + r)
            r += speed * pace * (0.45 + 0.8 / (0.35 + r)) * (0.7 + 0.6 * here)
            if r > 1.35 or r > 0.75 and rng.random() < dt * 0.25:
                if len(kept) < want:
                    kept.append(self._grain(rng))
                continue
            grain[0], grain[1] = angle, r
            kept.append(grain)
            k = z * (1.15 - 0.45 * r * r)
            fx = self.cx + (x - k * tilt[0]) * self.sx
            fy = self.cy + (y - k * tilt[1]) * self.sy
            if not (0 <= fx < w and 0 <= fy < h) or r < 0.08:
                continue
            col, row = int(fx), int(fy)
            n = row * w + col
            fade = min(1.0, (1.4 - r) * 1.6)
            tone = int((6 + 9 * heat) * fade)
            if tone < 2:
                continue
            hue = min(15, int(r * 11 + 3 * (1 - heat)))
            cell = buf[n]
            if braille:
                bit = POINTS[int(fy % 1 * 4) * 2 + int(fx % 1 * 2)][2]
                if cell >> 56 == 1:
                    old = self.ink[n]
                    if old & 15 > tone:
                        continue
                    bit |= cell & 255 if (old & 15) + 5 > tone else 0
                buf[n] = cell & 0xFFFFFF00000000 | inks[hue << 4 | tone] | bit | DOTS
            elif cell & 255 in (0, GLYPH["."]) and not cell >> 56:
                char = GLYPH["." if self.style == "ascii" or heat < 0.5 else "·"]
                buf[n] = cell & 0xFFFFFF00000000 | inks[hue << 4 | tone] | char
        del kept[want + 4 :]
        m.grains = kept

    @staticmethod
    def _grain(rng):
        return [
            rng.random() * math.tau,
            rng.uniform(0.03, 0.1),
            rng.uniform(0.55, 1.5),
            rng.uniform(-0.9, 0.9),
            rng.random(),
        ]

    def _optics(self, options):
        """Halo, core and diffraction rays as distances from the star."""
        w, h = self.w, self.h
        # Centered on a cell, the rays stay one point thick.
        cx, cy = int(self.cx) + 0.5, int(self.cy) + 0.5
        a = self.aspect
        size = self.sy
        core = max(0.42, size * 0.034)
        power = options["wr124_diffraction"]
        long, short = size * 0.5 * power, size * 0.2 * power
        halo = size * 0.34
        self.lens = []
        braille = self.style == "braille"
        rows = math.ceil(max(halo * 1.5, long)) + 1
        for row in range(max(0, int(cy - rows)), min(h, int(cy + rows) + 1)):
            cols = math.ceil(max(halo * 1.5, long) * a) + 1
            for col in range(max(0, int(cx - cols)), min(w, int(cx + cols) + 1)):
                dx, dy = (col + 0.5 - cx) / a, row + 0.5 - cy
                r = math.hypot(dx, dy)
                shine = 0.95 * math.exp(-((r / (core * 1.6)) ** 2))
                shine += 0.42 * math.exp(-r / (halo * 0.36))
                bits = solid = 0
                reach = 2.0
                for px, py, bit, _ in POINTS:
                    x, y = dx + px / a, dy + py
                    d = math.hypot(x, y)
                    if d < core:
                        bits |= bit
                        solid |= bit
                        reach = 0.0
                        continue
                    if not power:
                        continue
                    ray = 2.0
                    if -0.2 < y < 0:
                        ray = abs(x) / long
                    elif -0.3 / a < x < 0:
                        ray = abs(y) / long
                    elif abs(abs(x) - abs(y)) < 0.17:
                        ray = d / short
                    if ray < 1:
                        bits |= bit
                        reach = min(reach, ray)
                if shine < 0.03 and not bits:
                    continue
                glyph = 0
                if bits and not braille:
                    char = "|" if abs(dx) < 0.5 / a else "-"
                    if abs(dx) > 0.5 / a and abs(dy) > 0.5:
                        char = "\\" if dx * dy > 0 else "/"
                    if solid or r < 0.6:
                        char = "@"
                    glyph = GLYPH[char]
                elif bits:
                    glyph = bits | DOTS
                self.lens.append((row * w + col, shine, glyph, reach, bool(solid)))

    def _star(self, buf, m, options):
        """The core breathes slowly. Its rays grow and shrink with the light."""
        t = m.clock
        beat = 0.05 * math.sin(t * 0.7) + 0.03 * math.sin(t * 1.9 + 1)
        if m.state == "WAITING FOR APPROVAL":
            beat += 0.16 * math.sin(t * 1.9)
        elif m.state in ("THINKING", "EXECUTING"):
            beat += 0.07 * math.sin(t * 2.6)
        for age, power in m.pulses:
            beat += 0.35 * power * math.exp(-age * 9)
        glow = options["wr124_core"] * m.core * (1 + beat)
        spread = 0.62 + 0.38 * min(1.5, glow)
        white, halo = self.white, self.halo
        for n, shine, glyph, reach, solid in self.lens:
            cell = buf[n]
            under = cell >> 32 & 0xFFFFFF
            part = min(16, int(shine * glow * 16))
            paper = mix(under, halo, min(14, part))
            if part > 11:
                paper = mix(paper, white, min(16, (part - 10) * 3))
            if glyph and reach < spread:
                if solid:
                    ink = white
                else:
                    ray = max(3, int(16 * (1 - reach / spread) ** 0.7))
                    ink = mix(cell >> 8 & 0xFFFFFF, white, ray)
                    if cell >> 56 == 1:
                        glyph |= cell & 255
                buf[n] = ink << 8 | paper << 32 | glyph
            else:
                ink = mix(cell >> 8 & 0xFFFFFF, white, part // 2)
                buf[n] = ink << 8 | paper << 32 | cell & 0xFF000000000000FF
