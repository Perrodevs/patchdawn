"""Shared canvas for the gallery worlds.

Every cell holds two square pixels, drawn with a half block. A world paints its
still parts once in build() and only the moving parts in paint(). Positions are
functions of the clock, so a resize or a changed option never restarts a scene.
"""

import math
import random
import time
from functools import lru_cache

from continuum_code.worlds.engine.cell_color import GLYPH, mix, rgb24

UPPER = GLYPH["▀"]
TABLE = 4096
_rng = random.Random(1977)
RAND = [_rng.random() for _ in range(TABLE)]
SMOOTH = [v * v * (3 - 2 * v) for v in (i / 256 for i in range(257))]
# red, green, blue, strength of the light that a real event adds
TINTS = {
    "WAITING FOR APPROVAL": (0xFFB644, 0.12),
    "ERROR": (0xF35459, 0.24),
    "SUCCESS": (0xFFF1D5, 0.14),
}


def chance(*parts):
    """A repeatable number from 0 to 1 for these whole numbers."""
    n = 0
    for part in parts:
        n = (n * 1103 + int(part) * 7919 + 131) & 0xFFFFFF
        n ^= n >> 7
    return RAND[n % TABLE]


def noise(x, y, seed=0):
    ix, iy = math.floor(x), math.floor(y)
    u, v = SMOOTH[int((x - ix) * 256)], SMOOTH[int((y - iy) * 256)]
    a, b = (ix * 157 + iy * 2741 + seed * 947), ix * 157 + (iy + 1) * 2741 + seed * 947
    r = RAND
    top = r[a % TABLE] + (r[(a + 157) % TABLE] - r[a % TABLE]) * u
    low = r[b % TABLE] + (r[(b + 157) % TABLE] - r[b % TABLE]) * u
    return top + (low - top) * v


def cloud(x, y, seed=0, octaves=4):
    total = weight = 0.0
    part = 1.0
    for i in range(octaves):
        total += noise(x, y, seed + i * 17) * part
        weight += part
        part *= 0.5
        x, y = x * 2.03 + 5.2, y * 2.03 + 1.3
    return total / weight


def ease(v):
    v = 0 if v < 0 else min(v, 1)
    return v * v * (3 - 2 * v)


def ramp(stops, count):
    """Spread a few colors over a list of the given length."""
    out = []
    last = len(stops) - 1
    for i in range(count):
        k = i * last / max(1, count - 1)
        n = min(last - 1, int(k)) if last else 0
        out.append(mix(stops[n], stops[min(last, n + 1)], round((k - n) * 64), 64))
    return out


@lru_cache(maxsize=64)
def disk(radius, power=2.0):
    """Offsets and strengths, 0 to 1, of a soft round light."""
    reach = math.ceil(radius)
    out = []
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            d = math.hypot(dx, dy) / radius
            if d < 1:
                out.append((dx, dy, (1 - d) ** power))
    return tuple(out)


CUBE = (0, 95, 135, 175, 215, 255)


@lru_cache(maxsize=8192)
def blend_pair(color):
    """Two xterm colors that look like this one when they alternate.

    The 256 color cube jumps from 0 to 95, so a dark hue alone turns gray.
    """
    want = color >> 16, color >> 8 & 255, color & 255
    around = []
    for v in want:
        n = max(i for i, step in enumerate(CUBE) if step <= v)
        around.append((CUBE[n], CUBE[min(5, n + 1)]))
    gray = 8 + 10 * max(0, min(23, round((sum(want) / 3 - 8) / 10)))
    options = [(a, b, c) for a in around[0] for b in around[1] for c in around[2]]
    options += [(gray,) * 3, (max(8, gray - 10),) * 3, (min(238, gray + 10),) * 3]
    best = None
    for i, a in enumerate(options):
        for b in options[i:]:
            miss = sum((u + v - 2 * w) ** 2 for u, v, w in zip(a, b, want))
            # Prefer pairs close to each other, or the pattern becomes visible.
            miss += 0.35 * sum((u - v) ** 2 for u, v in zip(a, b))
            if best is None or miss < best[0]:
                best = miss, a, b
    return rgb24(best[1]), rgb24(best[2])


class Mood:
    """What the model is really doing, smoothed. It outlives a resize."""

    def __init__(self):
        self.heat = self.tool = self.wait = 0.0
        self.tint = 0
        self.glow = 0.0
        self.since_win = self.since_loss = 1e6
        self.wins = 0
        self.births = []
        self.seen = None
        self.store = {}

    def step(self, react, dt, reactive):
        state = react.state if reactive else "IDLE"
        blend = 1 - math.exp(-dt * 3)
        self.heat += ((state in ("THINKING", "EXECUTING")) - self.heat) * blend
        self.tool += ((state == "EXECUTING") - self.tool) * blend
        self.wait += ((state == "WAITING FOR APPROVAL") - self.wait) * blend
        self.since_win += dt
        self.since_loss += dt
        if state in ("SUCCESS", "ERROR") and react.since != self.seen:
            self.seen = react.since
            if state == "SUCCESS":
                self.since_win = 0
                self.wins += 1
            else:
                self.since_loss = 0
        color, strength = TINTS.get(state, (self.tint, 0))
        if strength:
            self.tint = color
        self.glow += (strength - self.glow) * (1 - math.exp(-dt * 4))


class Tones(dict):
    """Each color after dimming and tinting. Filled when first needed."""

    def __init__(self, gain, tint, part, other=None):
        super().__init__()
        self.args = gain, tint, part
        # With 256 colors, a second table holds the color of every other pixel.
        self.other = other

    def __missing__(self, color):
        gain, tint, part = self.args
        # The key stays the original color. Only the result takes the tint.
        lit = mix(color, tint, part, 64)
        r, g, b = lit >> 16, lit >> 8 & 255, lit & 255
        shown = rgb24((r * gain, g * gain, b * gain))
        if self.other is None:
            shown &= 0xFCFCFC
        else:
            shown, self.other[color] = blend_pair(shown & 0xF8F8F8)
        self[color] = shown
        return shown


class Scene:
    direct = True
    contiguous = False
    raster = None
    seed = 1
    # Worlds that follow the clock on the wall repaint when the light changes.
    daylight = False

    def __init__(self, width, height, options, inset=0, aspect=2.04):
        self.w, self.h = width, height * 2
        self.rows = height
        self.top = min(inset, max(0, height - 4)) * 2
        self.k = max(0.7, min(1.6, aspect / 2))
        self.opt = options
        self.amount = options["particles"] / 28
        self.rng = random.Random(self.seed)
        self.detail = 1.0
        self.still = False

    def bind(self, react, mode):
        if not hasattr(react, "gallery"):
            react.gallery = Mood()
        self.react = react
        self.mood = react.gallery
        self.coarse = self.opt["ascii"] or mode in ("16", "mono")
        self.vivid = mode == "256"
        self.native = mode == "truecolor" and not self.coarse
        self.hour, self.season = self.now()
        self.tones = None
        self._rebuild()

    def _rebuild(self):
        self.rng.seed(self.seed)
        if self.contiguous:
            from continuum_code.workspace.native_index import raster

            self.raster = raster(self.w, self.h, RAND)
        self.base = self.raster.pixels if self.raster else [0] * (self.w * self.h)
        self.sparks = []
        self.marks = {}
        self.build()
        # Leave out the stars that something was painted over.
        self.sparks = [s for s in self.sparks if self.base[s[0]] == s[4]]
        # Keep drawing into the same pinned array after the first build.
        if self.raster:
            self.px, self.base = self.base, self.base[:]
        else:
            self.px = self.base[:]

    def now(self):
        clock = time.localtime()
        hour = {"dawn": 6.2, "day": 12.0, "sunset": 18.6, "night": 23.0}.get(
            self.opt["scene_time"], clock.tm_hour + clock.tm_min / 60
        )
        season = self.opt["scene_season"]
        if season == "real":
            season = ("winter", "spring", "summer", "autumn")[clock.tm_mon % 12 // 3]
        return hour, season

    def advance(self, dt, still):
        self.still = still
        if still:
            return
        self.mood.step(self.react, max(0, min(0.25, dt)), self.opt["reactive"])
        if self.daylight:
            hour, season = self.now()
            if abs(hour - self.hour) > 0.15 or season != self.season:
                self.hour, self.season = hour, season
                self._rebuild()

    def build(self):
        """Paint the still parts on self.base."""

    def paint(self, px, t):
        """Paint the moving parts over a copy of self.base."""

    def sample(self, buf, clock, power, activity, *, progress=0, options=None, jets=0):
        px = self.px
        px[:] = self.base
        self.marks.clear()
        mood = self.mood
        self.paint(px, clock)
        gain = (
            self.opt["intensity"] * (1 - progress)
            + math.sqrt(self.opt["chat_intensity"]) * progress
        )
        if not self.still:
            gain *= 1 + 0.12 * mood.heat
        key = round(gain * 40) / 40, mood.tint, round(mood.glow * 64)
        if self.still:
            key = key[0], 0, 0
        gain, tint, part = key
        strength = self.opt.get("color_mix", 0)
        if strength:
            accent = self.opt["red"] << 16 | self.opt["green"] << 8 | self.opt["blue"]
            tint = mix(accent, tint, part, strength + part)
            part = min(64, part + strength)
        key = gain * getattr(self, "fade", 1.0), tint, part
        if self.tones is None or self.tones.args != key or len(self.tones) > 30000:
            self.tones = Tones(*key, {} if self.vivid else None)
        if self.native:
            from continuum_code.workspace.native_index import pack_cells

            if pack_cells(
                px, buf, self.w, key, UPPER, self.raster, getattr(self, "cover", ())
            ):
                self._marks(buf)
                return
        # Only store the current exposed part of each row. Marks are composed
        # afterwards so a disappearing glyph always reveals the original cell.
        w = self.w
        cover = getattr(self, "cover", ())
        tone = self.tones
        if getattr(self, "_row_key", None) != key:
            self._row_key = key
            self._rows = [None] * self.rows

        def colors(values, start):
            # __missing__ populates both palettes on first lookup. Anchor
            # dithering to the absolute column, including odd-width overlays.
            out = list(map(tone.__getitem__, values))
            out[start::2] = map(tone.other.__getitem__, values[start::2])
            return out

        for row in range(self.rows):
            skip = cover[row] if cover else 0
            if skip == w:
                self._rows[row] = None
                continue
            i = row * 2 * w
            upper = px[i + skip : i + w]
            lower = px[i + w + skip : i + 2 * w]
            previous = self._rows[row]
            start, end = row * w + skip, (row + 1) * w
            if previous and upper == previous[0] and lower == previous[1]:
                buf[start:end] = previous[2]
                continue
            if self.vivid:
                pairs = zip(colors(upper, skip & 1), colors(lower, (skip + 1) & 1))
            else:
                pairs = zip(map(tone.__getitem__, upper), map(tone.__getitem__, lower))
            if self.coarse:
                cells = [mix(a, b, 1, 2) << 32 for a, b in pairs]
            else:
                cells = [
                    a << 32 if a == b else UPPER | a << 8 | b << 32 for a, b in pairs
                ]
            self._rows[row] = upper, lower, cells
            buf[start:end] = cells
        self._marks(buf)

    def _marks(self, buf):
        tone = self.tones
        cover = getattr(self, "cover", ())
        for i, (glyph, color) in self.marks.items():
            if cover and i % self.w < cover[i // self.w]:
                continue
            buf[i] = buf[i] >> 32 << 32 & 0xFFFFFF00000000 | tone[color] << 8 | glyph

    # Drawing. Coordinates are pixels from the top left corner.

    def light(self, px, x, y, radius, color, strength=1.0, power=2.0):
        w, h = self.w, self.h
        x, y = round(x), round(y)
        if not (-radius < x < w + radius and -radius < y < h + radius):
            return
        gain = strength * 64
        if self.raster and power == 2:
            self.raster.light(x, y, radius, color, gain)
            return
        for dx, dy, part in disk(radius, power):
            intensity = int(part * gain)
            if intensity <= 0:
                continue
            a, b = x + dx, y + dy
            if 0 <= a < w and 0 <= b < h:
                i = b * w + a
                px[i] = mix(px[i], color, intensity, 64)

    def ball(self, px, x, y, radius, color):
        if self.raster:
            self.raster.ball(round(x), round(y), radius, self.k, color)
            return
        for dy in range(-int(radius), int(radius) + 1):
            half = round(math.sqrt(max(0, radius**2 - (dy * self.k) ** 2)) - 0.3)
            self.rect(px, round(x) - half, round(y) + dy, 2 * half + 1, 1, color)

    def dot(self, px, x, y, color, part=64):
        x, y = int(x), int(y)
        if 0 <= x < self.w and 0 <= y < self.h:
            i = y * self.w + x
            px[i] = color if part >= 64 else mix(px[i], color, int(part), 64)

    def line(self, px, x0, y0, x1, y1, color, part=64):
        if self.raster:
            self.raster.line(x0, y0, x1, y1, color, int(part))
            return
        steps = max(1, round(max(abs(x1 - x0), abs(y1 - y0))))
        if steps > 4 * (self.w + self.h):
            return
        dx, dy = (x1 - x0) / steps, (y1 - y0) / steps
        for n in range(steps + 1):
            self.dot(px, x0 + dx * n, y0 + dy * n, color, part)

    def rect(self, px, x, y, width, height, color):
        x0, x1 = max(0, int(x)), min(self.w, int(x + width))
        if x1 > x0:
            start, end = max(0, int(y)), min(self.h, int(y + height))
            if end <= start:
                return
            if self.raster:
                self.raster.rect(x0, x1, start, end, color)
                return
            if x1 == x0 + 1:
                # Fill a terrain column in one slice instead of one per pixel.
                px[start * self.w + x0 : end * self.w + x0 : self.w] = [color] * (
                    end - start
                )
                return
            row = [color] * (x1 - x0)
            for b in range(start, end):
                px[b * self.w + x0 : b * self.w + x1] = row

    def sprite(self, px, x, y, art, colors, flip=False, size=1):
        x, y = int(x), int(y)
        for j, text in enumerate(art):
            for i, char in enumerate(reversed(text) if flip else text):
                if char in colors:
                    if size == 1:
                        self.dot(px, x + i, y + j, colors[char])
                    else:
                        self.rect(
                            px, x + i * size, y + j * size, size, size, colors[char]
                        )

    def gradient(self, stops, start=0, end=None):
        end = self.h if end is None else end
        for y, color in enumerate(ramp(stops, max(1, end - start)), start):
            if 0 <= y < self.h:
                if self.raster:
                    self.raster.rect(0, self.w, y, y + 1, color)
                else:
                    self.base[y * self.w : (y + 1) * self.w] = [color] * self.w

    def scatter(self, count, bottom=None, colors=(0xC4DFFF, 0xFFF8F0, 0xF5DCC2)):
        """Still stars. A few of them twinkle."""
        if not self.opt["stars"]:
            return
        area = self.w * (self.h if bottom is None else max(1, bottom))
        for _ in range(int(count * area / 10000 * min(2, 0.4 + 0.6 * self.amount))):
            i = self.rng.randrange(area)
            color = self.rng.choice(colors)
            level = 10 + int(46 * self.rng.random() ** 3)
            self.base[i] = mix(self.base[i], color, level, 64)
            if level > 28:
                self.sparks.append(
                    (i, color, level, self.rng.random() * 6.3, self.base[i])
                )

    def twinkle(self, px, t):
        for i, color, level, phase, _ in self.sparks:
            # Round slowly so that a star changes only a few times per second.
            part = level + 3 * round(4 * math.sin(t * (0.5 + phase / 6) + phase))
            px[i] = mix(self.base[i], color, part, 64)

    def mirror(self, px, shore, bottom, tint, part, t=0.0, wave=1.0):
        """Reflect the finished picture above the shore in rippling water."""
        w = self.w
        tone = {}
        # A few ripples per second look calm and send far less text.
        t = math.floor(t * 5) / 5
        for y in range(shore, min(bottom, self.h)):
            depth = y - shore
            source = shore - 1 - depth
            if source < 0:
                break
            shift = round(
                wave
                * (1 + depth * 0.06)
                * math.sin(depth * 0.9 + t * 1.3 + math.sin(depth * 0.37 - t * 0.5))
            )
            row = px[source * w : source * w + w]
            if shift > 0:
                row = row[:1] * shift + row[:-shift]
            elif shift:
                row = row[-shift:] + row[-1:] * -shift
            for color in set(row):
                if color not in tone:
                    tone[color] = mix(color, tint, part, 64)
            px[y * w : y * w + w] = map(tone.__getitem__, row)


def sun(hour):
    """Light from 0 at night to 1 at noon, and warmth around dawn and dusk."""
    light = ease((math.sin((hour - 6) / 12 * math.pi) + 0.25) / 0.85)
    warm = max(0.0, 1 - abs(hour - 6.4) / 1.7, 1 - abs(hour - 18.4) / 1.9)
    return light, ease(warm)


def sky_stops(hour):
    light, warm = sun(hour)
    night = (0x050817, 0x0B1230, 0x1A2450)
    day = (0x2E6FB8, 0x6CB0E0, 0xCBE8F2)
    dusk = (0x2A2358, 0xB04A78, 0xFFB070)
    part = round(light * 64)
    return tuple(
        mix(mix(n, d, part, 64), k, round(warm * 52), 64)
        for n, d, k in zip(night, day, dusk)
    )
