"""Winter Wonderland. A procedural Christmas landscape for the ambient engine.

The still landscape is painted once per geometry as material keys. Light turns
those keys into colors, so a new hour recolors the whole view without redrawing
it. Clouds, reflections, snow, smoke and lamps are layered on that result.
"""

import math
import random

from continuum_code.worlds.engine.cell_color import (
    BLOCKS,
    GLYPH,
    QUADS,
    mix,
    pack,
    rgb24,
)
from continuum_code.worlds.winter.winter_light import (
    Climate,
    daylight,
    lerp,
    moon_track,
    smooth,
    sun_track,
)

SKY, LAKE = -1, -2
FLAKES = 640
PUFFS = 54

# Dark tone, light tone and exposure to a low sun.
MATERIALS = {
    "far": ((92, 104, 136), (214, 222, 238), 0.7),
    "peak": ((62, 72, 98), (238, 243, 252), 0.8),
    "ridge": ((40, 50, 72), (118, 130, 154), 0.6),
    "wood": ((24, 44, 48), (74, 104, 100), 0.4),
    "pine": ((16, 40, 34), (72, 122, 84), 0.55),
    "frost": ((120, 144, 164), (246, 250, 255), 0.8),
    "trunk": ((30, 20, 16), (96, 66, 46), 0.5),
    "snow": ((132, 152, 186), (250, 252, 255), 1.0),
    "drift": ((150, 168, 198), (255, 255, 255), 1.0),
    "path": ((84, 94, 124), (172, 182, 206), 0.8),
    "shade": ((92, 112, 154), (184, 198, 226), 0.25),
    "ice": ((128, 166, 192), (232, 246, 252), 0.8),
    "log": ((62, 36, 22), (164, 106, 62), 0.7),
    "gable": ((76, 44, 27), (184, 122, 74), 0.75),
    "beam": ((30, 17, 11), (104, 66, 42), 0.6),
    "roof": ((138, 156, 192), (255, 255, 255), 1.0),
    "eave": ((60, 74, 104), (150, 166, 198), 0.6),
    "stone": ((48, 46, 52), (146, 140, 142), 0.7),
    "door": ((74, 18, 18), (162, 46, 38), 0.6),
    "wreath": ((14, 48, 26), (62, 128, 62), 0.5),
}
NAMES = tuple(MATERIALS)
BULBS = ((255, 74, 62), (255, 206, 92), (84, 222, 112), (86, 158, 255), (255, 132, 214))
WARM = (255, 172, 84)
GLOW = (255, 206, 118)
EMBER = (255, 176, 60)


def noise(seed):
    """Tiny seeded value noise. Returns a function of two coordinates."""
    rng = random.Random(seed)
    grid = [rng.random() for _ in range(4096)]

    def at(x, y=0.0):
        i, j = math.floor(x), math.floor(y)
        u, v = smooth(x - i), smooth(y - j)
        a = grid[(i + j * 57) & 4095]
        b = grid[(i + 1 + j * 57) & 4095]
        c = grid[(i + (j + 1) * 57) & 4095]
        d = grid[(i + 1 + (j + 1) * 57) & 4095]
        return (a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v

    return at


def fbm(source, x, y=0.0):
    return (
        source(x, y) * 0.55
        + source(x * 2.1 + 9, y * 2.1) * 0.3
        + source(x * 4.3 + 31, y * 4.3) * 0.15
    )


class Memory:
    """Motion state in normalized coordinates. Survives resize and new options."""

    def __init__(self):
        self.climate = Climate()
        self.rng = random.Random()
        self.flakes = []
        self.smoke = self.sway = self.cloud = self.twinkle = self.clock = 0.0
        self.glow = self.draft = self.lights = 1.0
        self.amber = self.flash = self.flicker = 0.0
        self.meteor = None
        self.quiet = 25.0
        self.state = "IDLE"


class WinterWonderland:
    direct = True

    def __init__(self, width, height, options, inset=0, aspect=2.04):
        self.w, self.h = width, height
        self.inset = min(inset, max(0, height - 6))
        self.aspect = aspect
        self.ascii = options["ascii"]
        self.react = None
        self.mode = "truecolor"
        size = width * height
        self.paper = [SKY] * size
        self.ink = [None] * size
        self.glyph = [0] * size
        self.near = bytearray(size)
        self.keys, self.key_list = {}, []
        self.warm, self.panes, self.bulbs, self.porch = {}, [], [], []
        self.chimney = self.door = None
        self.lit = None
        self.lamp_step = None
        self.cloud_step = None
        self.ripple_step = None
        self.base = [0] * size
        self.view = height - self.inset
        self.horizon = self.inset + round(self.view * 0.45)
        self.shore = self.inset + round(self.view * 0.66)
        self._paint()
        self._index()

    def bind(self, react, mode):
        self.react, self.memory, self.mode = react, react.memory, mode

    def advance(self, dt, still):
        # A long pause resumes where it stopped instead of jumping ahead.
        self.dt, self.still = 0 if still else max(0.0, min(0.25, dt)), still

    # Landscape. Every painter writes keys and never final colors.

    def _key(self, name, shade, haze=0.0):
        level = min(15, max(0, int(shade * 16)))
        key = (NAMES.index(name), level, min(7, max(0, int(haze * 8))))
        if key not in self.keys:
            self.keys[key] = len(self.key_list)
            self.key_list.append(key)
        return self.keys[key]

    def _put(self, x, y, paper=None, ink=None, glyph=" ", near=None):
        if not (0 <= x < self.w and 0 <= y < self.h):
            return
        n = y * self.w + x
        if paper is not None:
            self.paper[n] = paper
        if ink is not None:
            self.ink[n] = ink
        self.glyph[n] = GLYPH[glyph]
        if near is not None:
            self.near[n] = near

    def _edge(self, x, top, key, near):
        """Top of a silhouette. Fractions become lower blocks over the backdrop."""
        y = math.floor(top)
        part = 1 - (top - y)
        if self.ascii:
            if part > 0.62:
                self._put(x, y, key, None, " ", near)
            elif part > 0.2:
                self._put(x, y, None, key, "_" if part < 0.42 else ".", near)
        elif part >= 0.06:
            level = min(7, int(part * 8))
            self._put(x, y, None, key, BLOCKS[level], near)
        return y + 1

    def _corners(self, x, y, inside):
        """Bit mask of the covered corners of a cell."""
        return sum(
            bit
            for bit, dx, dy in (
                (1, 0.25, 0.25),
                (2, 0.75, 0.25),
                (4, 0.25, 0.75),
                (8, 0.75, 0.75),
            )
            if inside(x + dx, y + dy)
        )

    def _crest(self, x, left, right, key, near):
        """Silhouette between two heights. Steep parts use quarter blocks."""
        if self.ascii or abs(left - right) < 0.55:
            return self._edge(x, (left + right) / 2, key, near)
        low = math.ceil(max(left, right))
        for row in range(math.floor(min(left, right)), low):
            mask = self._corners(
                x, row, lambda u, v: v >= left + (right - left) * (u - x)
            )
            if mask == 15:
                self._put(x, row, key, None, " ", near)
            elif mask:
                self._put(x, row, None, key, QUADS[mask], near)
        return low

    def _paint(self):
        rng = random.Random(1225)
        self._mountains()
        self._treeline()
        self._ground()
        self._water()
        self._grove(rng)
        self._cabin(rng)
        self._foreground(rng)

    def _mountains(self):
        w, view = self.w, self.view
        ground = noise(77)
        relief = noise(78)
        rough = noise(79)
        for name, high, scale, offset, haze in (
            ("far", 0.27, 3.1, 0.0, 0.56),
            ("peak", 0.225, 4.6, 40.0, 0.25),
        ):
            tops = []
            for x in range(-1, w + 1):
                u = (x + 0.5) / w
                valley = 0.34 + 0.66 * smooth((abs(u - 0.47) - 0.05) / 0.3)
                ridge = 1 - abs(2 * fbm(ground, u * scale + offset) - 1)
                crag = rough(u * scale * 9 + offset) * 0.14
                tops.append(
                    self.horizon - view * high * valley * (0.32 + ridge * 0.9 + crag)
                )
            for x in range(w):
                top = tops[x + 1]
                slope = (tops[x + 2] - tops[x]) * self.aspect / 2
                y = self._crest(
                    x,
                    (tops[x] + top) / 2,
                    (tops[x + 2] + top) / 2,
                    self._key(name, 0.93, haze),
                    0,
                )
                for row in range(y, self.horizon + 1):
                    depth = (row - top) / max(1, self.horizon - top)
                    grain = fbm(relief, x * 0.21 + row * 0.33 + offset, row * 0.5)
                    face = 0.5 + max(-0.36, min(0.36, slope * 0.3))
                    snowy = 0.78 - depth * 0.62 + (grain - 0.5) * 0.9
                    if snowy > 0.34 or name == "far":
                        shade = 0.42 + face * 0.42 + (grain - 0.5) * 0.55
                        body, mark = self._key(name, shade, haze + depth * 0.14), " "
                        if grain > 0.6:
                            mark = "\\" if slope > 0 else "/"
                        detail = self._key(name, shade - 0.17, haze + depth * 0.14)
                    else:
                        shade = 0.2 + face * 0.55 + (grain - 0.5) * 0.4
                        body = self._key("ridge", shade, haze + depth * 0.14)
                        detail = self._key(name, 0.5 + face * 0.3, haze + 0.1)
                        mark = "^" if grain > 0.52 else "'" if grain > 0.42 else " "
                    self._put(x, row, body, detail, mark, 0)

    def _treeline(self):
        """Distant forest as two ragged bands along the horizon."""
        rng = random.Random(31)
        swell = noise(32)
        for band, high, haze, drop in ((0, 0.085, 0.42, 0), (1, 0.07, 0.24, 1)):
            step = max(2.6, self.view * (0.045 + 0.025 * band) * self.aspect * 0.8)
            tops = [self.horizon + drop + 0.4 - self.view * 0.02] * (2 * self.w)
            x = -step
            while x < self.w + step:
                tall = (
                    self.view * high * (0.55 + 0.75 * swell(x / self.w * 7 + band * 9))
                )
                tall *= rng.uniform(0.7, 1.2)
                half = step * rng.uniform(0.75, 1.1)
                for i in range(int(2 * (x - half)), int(2 * (x + half)) + 2):
                    if 0 <= i < len(tops):
                        # Concave flanks read as conifers, straight ones as tents.
                        rise = max(0, 1 - abs(i / 2 + 0.25 - x) / half) ** 1.35
                        top = self.horizon + drop + 0.4 - tall * (0.3 + 0.7 * rise)
                        tops[i] = min(tops[i], top)
                x += step * rng.uniform(0.55, 1.0)
            for i in range(self.w):
                shade = (
                    0.3 + 0.3 * swell(i * 0.3 + 60 * band) + rng.uniform(-0.05, 0.05)
                )
                left, right = tops[2 * i], tops[2 * i + 1]
                y = self._crest(
                    i, left, right, self._key("wood", shade + 0.16, haze), 0
                )
                for row in range(y, self.horizon + drop + 1):
                    deep = (row - y) / max(1, tall)
                    self._put(
                        i,
                        row,
                        self._key("wood", shade - 0.16 * deep, haze),
                        self._key("frost", 0.35, haze + 0.2),
                        "'" if rng.random() < 0.13 else " ",
                        0,
                    )

    def _bank(self, x):
        """Far edge of the snowfield, rising toward both sides."""
        u = (x + 0.5) / self.w
        side = smooth((abs(u - 0.47) - 0.17) / 0.22)
        wave = 0.6 * math.sin(u * 11) + 0.35 * math.sin(u * 27 + 1)
        return self.shore - (self.shore - self.horizon - 0.6) * side + wave * 0.5

    def _ground(self):
        dunes = noise(5)
        self.dunes = dunes
        rng = random.Random(6)
        for x in range(self.w):
            top = self._bank(x)
            y = self._edge(x, top, self._key("drift", 0.8, 0.12), 1)
            for row in range(y, self.h):
                depth = (row - self.horizon) / max(1, self.h - self.horizon)
                scale = 0.32 / (0.35 + depth)
                swell = fbm(dunes, x * 0.075 * scale * 2, row * 0.52)
                ridge = dunes(x * 0.05 * scale * 2 + 50, row * 0.9 + 7)
                shade = 0.6 + (swell - 0.5) * 0.85 + (ridge - 0.5) * 0.3
                shade += 0.07 * depth
                haze = max(0, 0.16 - depth * 0.3)
                name = "drift" if ridge > 0.64 else "snow"
                roll = rng.random()
                mark = " "
                if roll < 0.05 + 0.05 * depth:
                    mark = rng.choice(".,`'")
                elif ridge > 0.72 and roll < 0.42:
                    mark = "~" if depth > 0.45 else "-"
                elif swell < 0.34 and roll < 0.3:
                    mark = "."
                self._put(
                    x,
                    row,
                    self._key(name, shade, haze),
                    self._key(name, shade + (-0.26 if roll < 0.7 else 0.3), haze),
                    mark,
                    1,
                )

    def _water(self):
        """Lake between the far forest and the snowfield, icy at its edges."""
        crack = noise(12)
        self.lake = []
        top = self.horizon + 1
        for row in range(top, self.shore + 2):
            cells = []
            for x in range(self.w):
                n = row * self.w + x
                gap = self._bank(x) - row
                if gap <= 0 or not 0 <= row < self.h:
                    continue
                u = abs((x + 0.5) / self.w - 0.47)
                rim = min(gap / 1.6, (row - top + 1.0) / 1.1)
                slab = fbm(crack, x * 0.085, row * 0.8)
                frozen = 1 - rim * 0.75 + (slab - 0.5) * 1.5 + max(0, u - 0.2) * 2.4
                if frozen > 0.62:
                    shade = 0.5 + (slab - 0.4) * 0.9
                    mark = " "
                    if slab > 0.62:
                        mark = "_"
                    elif slab < 0.3:
                        mark = "-"
                    self._put(
                        x,
                        row,
                        self._key("ice", shade, 0.18),
                        self._key("frost", 0.9, 0.1),
                        mark,
                        1,
                    )
                elif gap >= 1:
                    self._put(x, row, LAKE, None, " ", 1)
                    cells.append((n, x))
                else:
                    self.paper[n] = LAKE
                    cells.append((n, x))
            if cells:
                self.lake.append((row, cells))

    def _shadow(self, x, y, reach, width, side):
        """A soft shadow on the snow, away from the valley where the sun sets."""
        for i in range(max(1, round(reach))):
            row = round(y) + i
            fade = 1 - i / max(1, reach)
            span = max(1, width * (0.45 + 0.55 * fade))
            center = x + side * i * self.aspect * 0.85
            for col in range(round(center - span), round(center + span) + 1):
                if not (0 <= col < self.w and 0 <= row < self.h):
                    continue
                n = row * self.w + col
                key = self.paper[n]
                if key < 0 or NAMES[self.key_list[key][0]] not in ("snow", "drift"):
                    continue
                _, shade, haze = self.key_list[key]
                self.paper[n] = self._key(
                    "shade", shade / 16 + 0.12 - 0.12 * fade, haze / 8
                )

    def _pine(self, rng, x, base, tall, *, haze=0.0, near=2, festive=False, snow=0.5):
        """One conifer. Tier ledges hold snow and the undersides stay dark."""
        top = base - tall
        spread = tall * self.aspect * rng.uniform(0.235, 0.29)
        tiers = max(2, round(tall / 2.6))
        lean = rng.uniform(-0.25, 0.25)
        first = max(0, math.floor(top))
        trunk = max(1, round(tall * 0.07))
        if near > 1 and tall > 4:
            self._shadow(
                x, base, tall * 0.34, spread * 0.6, -1 if x < self.w / 2 else 1
            )
        lamps = []
        ragged = [rng.uniform(0.9, 1.06) for _ in range(2 * math.ceil(tall) + 4)]

        def reach(v):
            t = (v - top) / tall
            if not 0 <= t <= 1:
                return -1
            inside = t * tiers % 1
            step = ragged[int((v - top) * 2)]
            return max(0.35, spread * (0.06 + 0.94 * t) * (0.6 + 0.46 * inside) * step)

        def covered(u, v):
            return abs(u - x - lean * (v - top) / tall) <= reach(v)

        for row in range(first, math.ceil(base)):
            t = min(1, max(0, (row + 0.5 - top) / tall))
            inside = t * tiers % 1
            half = max(0.5, reach(row + 0.5), reach(row + 0.75), reach(row + 0.25))
            for col in range(math.floor(x - half - 1), math.floor(x + half + 1) + 1):
                mask = self._corners(col, row, covered)
                if not mask:
                    continue
                across = max(-1, min(1, (col + 0.5 - x) / half))
                shade = 0.52 - 0.2 * across - 0.26 * inside + rng.uniform(-0.1, 0.1)
                ledge = snow * (1.1 - inside * 1.2) + abs(across) * 0.34 - 0.12
                snowy = rng.random() < ledge
                glow = 0.7 - 0.27 * across + rng.uniform(-0.1, 0.1)
                if mask != 15:
                    # Quarter blocks let the scene show through the outline.
                    tone = (
                        self._key("frost", glow, haze)
                        if snowy
                        else self._key("pine", shade * 0.8, haze)
                    )
                    mark = QUADS[mask]
                    if self.ascii:
                        mark = "^" if mask == 12 else "/" if across < 0 else "\\"
                    self._put(col, row, None, tone, mark, near)
                    continue
                if snowy:
                    # Snow rests on the top half of a bough, needles show below.
                    self._put(
                        col,
                        row,
                        self._key("pine", shade * 0.72, haze),
                        self._key("frost", glow, haze),
                        rng.choice("*~=*" if self.ascii else "▀▀▀▛▜*"),
                        near,
                    )
                else:
                    self._put(
                        col,
                        row,
                        self._key("pine", shade * 0.72, haze),
                        self._key("pine", shade + 0.26, haze),
                        rng.choice("^'\"/\\*;^ ") if tall > 4 else rng.choice("' ^"),
                        near,
                    )
                    if festive and rng.random() < 0.085 and 0 < row < self.h:
                        lamps.append((col, row))
        for i in range(trunk if near > 1 and tall > 5 else 0):
            for col in range(
                math.floor(x - tall * 0.03), math.floor(x + tall * 0.03) + 1
            ):
                self._put(
                    col,
                    math.ceil(base) + i,
                    self._key("trunk", 0.4, haze),
                    self._key("trunk", 0.7, haze),
                    "|",
                    near,
                )
        for col, row in lamps:
            self._bulb(col, row, rng)
        if festive and 0 <= first < self.h and 0 <= round(x) < self.w:
            self._bulb(round(x), first, rng, star=True)

    def _bulb(self, x, y, rng, *, star=False):
        if 0 <= x < self.w and 0 <= y < self.h:
            color = GLOW if star else rng.choice(BULBS)
            self.bulbs.append(
                (y * self.w + x, rgb24(color), rng.random() * math.tau, star)
            )

    def _grove(self, rng):
        """Pines at three depths, crowding the left and thinning to the lake."""
        w, view = self.w, self.view
        dense = max(0.55, min(1.6, w / 120))
        plans = []
        for count, low, high, spread, haze, near in (
            (17, 0.13, 0.2, 0.4, 0.24, 1),
            (10, 0.22, 0.34, 0.3, 0.1, 2),
        ):
            total = round(count * dense)
            for i in range(total):
                u = (i + rng.uniform(0.1, 0.9)) / total * spread
                far = u / spread
                tall = view * rng.uniform(low, high) * (1.1 - 0.42 * far)
                sink = (
                    0.12 * view * (1 - far) * (near - 1) + rng.uniform(0, 0.05) * view
                )
                plans.append((u, tall, sink, haze, near, rng.random() < 0.4))
        # The far shore behind the cabin has its own small wood.
        for i in range(round(11 * dense)):
            u = 0.71 + 0.31 * (i + rng.random()) / round(11 * dense)
            plans.append(
                (
                    u,
                    view * rng.uniform(0.17, 0.32),
                    rng.uniform(0, 0.03) * view,
                    0.2,
                    1,
                    0,
                )
            )
        rows = []
        for u, tall, sink, haze, near, festive in plans:
            x = u * w
            base = self._bank(min(w - 1, max(0, int(x)))) + 1 + sink
            rows.append((base, x, tall, haze, near, festive and near > 1))
        for base, x, tall, haze, near, festive in sorted(rows):
            if tall >= 2:
                self._pine(
                    rng, x, base, tall, haze=haze, near=near, festive=festive, snow=0.56
                )

    def _foreground(self, rng):
        w, view = self.w, self.view
        big = [
            (0.035, 0.62, 1.03, False),
            (0.155, 0.47, 1.0, True),
            (0.262, 0.31, 0.93, False),
        ]
        if w >= 70:
            big.append((0.985, 0.42, 1.05, False))
        for u, tall, base, festive in big:
            size = min(view * tall, w * 0.3)
            if size >= 3:
                self._pine(
                    rng,
                    u * w,
                    self.inset + view * base,
                    size,
                    near=3,
                    festive=festive,
                    snow=0.6,
                )

    def _cabin(self, rng):
        """A log cabin seen from its front corner, with a long snowy roof."""
        w, view, a = self.w, self.view, self.aspect
        high = view * 0.46
        wide = min(high * a * 1.42, w * 0.34)
        high = min(high, wide / (a * 1.2))
        if wide < 11 or high < 4:
            return
        wide, high = round(wide), round(high)
        base = self.inset + round(view * 0.82)
        left = min(round(w * 0.8 - wide / 2), w - wide - 2)
        top = base - high
        front = round(wide * 0.42)
        eave = top + max(2, round(high * 0.5))
        peak = left + front / 2
        slope = (front / 2 + 1) / max(1, eave - top)
        side = wide - front
        self._shadow(left + wide * 0.62, base + 1, high * 0.3, wide * 0.42, 1)

        # Side wall, then the gable that faces the path.
        for row in range(eave, base + 1):
            log = (row - eave) % 2
            for col in range(left + front, left + wide):
                far = (col - left - front) / side
                shade = 0.5 - 0.14 * far - 0.12 * log + rng.uniform(-0.05, 0.05)
                if row == eave:
                    shade -= 0.2
                self._put(
                    col,
                    row,
                    self._key("log", shade),
                    self._key("log", shade - 0.22),
                    rng.choice("====-=" if log else "______"),
                    2,
                )
            self._put(
                left + wide - 1, row, self._key("beam", 0.5), self._key("log", 0.8), "O"
            )
        for row in range(top + 1, base + 1):
            for col in range(left, left + front):
                mask = self._corners(
                    col,
                    row,
                    lambda u, v: abs(u - peak) <= min(front / 2, (v - top) * slope),
                )
                if not mask:
                    continue
                log = (row - top) % 2
                shade = 0.62 - 0.12 * log + rng.uniform(-0.05, 0.05)
                if mask != 15:
                    if not self.ascii:
                        self._put(
                            col, row, None, self._key("gable", shade), QUADS[mask], 2
                        )
                    continue
                if row > eave and col in (left, left + front - 1):
                    self._put(
                        col,
                        row,
                        self._key("beam", 0.6),
                        self._key("gable", 0.9),
                        "O",
                        2,
                    )
                    continue
                self._put(
                    col,
                    row,
                    self._key("gable", shade),
                    self._key("gable", shade - 0.24),
                    rng.choice("====-=" if log else "______"),
                    2,
                )

        # Snowy roof. Its right edge runs parallel to the gable slope.
        def field(u, v):
            step = (v - top + 0.4) * slope
            return peak + step - 0.6 <= u <= peak + side + step + 1

        def rim(u, v):
            # Rounded snow along the front slope.
            step = (v - top + 0.4) * slope
            return -1.9 <= u - (peak - step) <= 0.6 and v < eave + 0.6

        for row in range(top, eave + 1):
            depth = (row - top) / max(1, eave - top)
            for col in range(left - 3, min(w, left + wide + 4)):
                body = self._corners(col, row, field) if row < eave else 0
                edge = self._corners(col, row, rim)
                if not (body or edge):
                    continue
                swell = self.dunes(col * 0.13, row * 0.6 + 30)
                shade = 0.8 - 0.3 * depth + (swell - 0.5) * 0.6
                name = "roof"
                if edge:
                    shade = 0.95
                mask = body | edge
                if mask != 15:
                    if not self.ascii:
                        self._put(
                            col, row, None, self._key(name, shade), QUADS[mask], 2
                        )
                    continue
                roll = rng.random()
                mark = (
                    "." if roll < 0.08 else "~" if swell > 0.66 and roll < 0.35 else " "
                )
                self._put(
                    col,
                    row,
                    self._key(name, shade),
                    self._key(name, shade - 0.35),
                    mark,
                    2,
                )
        for col in range(math.floor(peak), math.floor(peak + side) + 1):
            self._edge(col, top - 0.55, self._key("roof", 0.97), 2)
        for col in range(left + front - 1, min(w, left + wide + 2)):
            lip = "'" if rng.random() < 0.5 else "`" if rng.random() < 0.4 else '"'
            self._put(
                col, eave, self._key("eave", 0.3), self._key("roof", 0.98), lip, 2
            )

        # Chimney. Smoke starts from this exact opening.
        stack = max(2, round(wide * 0.075))
        cx = round(peak + side * 0.66)
        foot = top + max(1, round((eave - top) * 0.34))
        crown = top - max(2, round(high * 0.19))
        for row in range(crown, foot + 1):
            for col in range(cx, cx + stack):
                shade = 0.62 - 0.32 * (col - cx) / stack + rng.uniform(-0.1, 0.1)
                self._put(
                    col,
                    row,
                    self._key("stone", shade),
                    self._key("stone", shade - 0.25),
                    rng.choice("#[]%="),
                    2,
                )
        for col in range(cx - 1, cx + stack + 1):
            self._put(col, crown, self._key("roof", 0.9), None, " ", 2)
        self.chimney = (cx + stack / 2, crown - 0.4, max(1.0, stack / 2))

        # Door, wreath and lamp.
        door_h = max(2, round((base - eave) * 0.72))
        door_w = max(2, round(front * 0.2))
        dx = round(peak - door_w / 2)
        for row in range(base - door_h + 1, base + 1):
            for col in range(dx - 1, dx + door_w + 1):
                edge = col in (dx - 1, dx + door_w)
                self._put(
                    col,
                    row,
                    self._key("beam" if edge else "door", 0.35 if edge else 0.55),
                    self._key("door", 0.25),
                    " " if edge else "|" if (col - dx) % 2 else " ",
                    2,
                )
        for col in range(dx - 1, dx + door_w + 1):
            self._put(
                col,
                base - door_h,
                self._key("beam", 0.5),
                self._key("roof", 0.9),
                "_",
                2,
            )
        self.door = (dx + door_w / 2, base)
        if door_w >= 3 and door_h >= 3:
            row = base - door_h + 2
            mid = dx + door_w // 2
            green, bow = self._key("wreath", 0.85), self._key("wreath", 0.3)
            for col, mark in ((mid - 1, "("), (mid, "o"), (mid + 1, ")")):
                self._put(col, row, bow, green, mark, 2)
            self.bulbs.append((row * w + mid, rgb24((255, 70, 58)), 0.4, False))
        lamp = (base - door_h - 1) * w + dx + door_w // 2
        self.porch.append(lamp)

        # Windows keep a list of panes. Their light is computed every frame.
        def window(x, y, cols, rows, phase):
            for row in range(y, y + rows):
                for col in range(x - 1, x + cols + 1):
                    if not (0 <= col < w and 0 <= row < self.h):
                        continue
                    if col in (x - 1, x + cols):
                        self._put(col, row, self._key("beam", 0.4), None, " ", 2)
                        continue
                    cross = cols >= 4 and col == x + cols // 2
                    self._put(
                        col, row, self._key("beam", 0.3), None, "|" if cross else " ", 2
                    )
                    fall = 1 - 0.28 * abs((col - x + 0.5) / cols - 0.5) * 2
                    fall *= 1 - 0.16 * (row - y) / rows
                    self.panes.append((row * w + col, fall, phase, cross))
            for col in range(x - 1, x + cols + 1):
                self._put(
                    col,
                    y + rows,
                    self._key("roof", 0.8),
                    self._key("eave", 0.5),
                    "_",
                    2,
                )

        wall = base - eave
        rows = max(1, round(wall * 0.42))
        cols = max(2, round(side * 0.2))
        sill = eave + max(1, round(wall * 0.26))
        for i, part in enumerate((0.13, 0.58) if side >= 16 else (0.3,)):
            window(left + front + round(side * part), sill, cols, rows, 1.7 * i)
        if front >= 13:
            small = max(2, round(front * 0.13))
            window(
                round(peak - small / 2), top + round((eave - top) * 0.55), small, 1, 4.0
            )
            if front >= 17:
                window(left + round(front * 0.11), sill, small, rows, 2.6)
                window(
                    left + front - round(front * 0.11) - small, sill, small, rows, 3.1
                )

        # Garlands follow the eave and both sides of the gable.
        gap = 3 if wide >= 34 else 2
        for col in range(left + front + 1, left + wide, gap):
            self._bulb(col, eave, rng)
        for row in range(top + 1, eave + 1, 1 if eave - top < 7 else 2):
            step = (row - top + 0.5) * slope
            self._bulb(math.floor(peak - step) + 1, row, rng)
            self._bulb(math.floor(peak + step) - 1, row, rng)

        self._path(base)
        self._warmth(left, base, wide, front, dx, door_w)
        self._pine(
            rng,
            left - wide * 0.1,
            base + 0.2,
            high * 0.62,
            near=2,
            festive=True,
            snow=0.5,
        )

    def _path(self, base):
        """Trodden snow from the doorstep to the lower edge of the view."""
        rng = random.Random(8)
        x, _ = self.door
        length = max(1, self.h - base - 1)
        for row in range(base + 1, self.h):
            t = (row - base) / length
            center = x + (self.w * 0.56 - x) * t**1.4 + math.sin(t * 5) * 2.0 * t
            half = 2.4 + t * self.w * 0.055
            for col in range(math.floor(center - half), math.ceil(center + half)):
                if not 0 <= col < self.w:
                    continue
                edge = abs(col + 0.5 - center) / half
                if edge > 0.86:
                    self._put(col, row, self._key("drift", 0.95), None, " ", 1)
                    continue
                step = self.dunes(col * 0.3, row * 1.3 + 90)
                shade = 0.42 + (step - 0.5) * 0.7
                self._put(
                    col,
                    row,
                    self._key("path", shade),
                    self._key("path", shade - 0.28),
                    rng.choice("oo.,") if step < 0.38 and rng.random() < 0.5 else " ",
                    1,
                )

    def _warmth(self, left, base, wide, front, dx, door_w):
        """Light spilled over the snow, strongest under windows and the door."""
        pools = [(dx + door_w / 2, 1.0, front * 0.55)]
        pools.append((left + front + (wide - front) * 0.24, 0.8, wide * 0.17))
        pools.append((left + front + (wide - front) * 0.7, 0.8, wide * 0.17))
        for row in range(base + 1, min(self.h, base + 9)):
            for col in range(max(0, left - 14), min(self.w, left + wide + 12)):
                light = 0
                for x, power, span in pools:
                    d = ((col + 0.5 - x) / span) ** 2
                    d += ((row - base - 0.5) * self.aspect / (span * 0.62)) ** 2
                    light += power * math.exp(-d)
                if light > 0.05:
                    n = row * self.w + col
                    if self.near[n] == 1:
                        self.warm[n] = min(1.0, light)

    def _index(self):
        """Group cells by how often they change."""
        w = self.w
        self.sky_cells = [
            (n, n % w, n // w) for n, key in enumerate(self.paper) if key == SKY
        ]
        # Later painters may have covered part of the lake.
        self.lake = [
            (row, [(n, x) for n, x in cells if self.paper[n] == LAKE])
            for row, cells in self.lake
        ]
        self.open = {n for n, _, _ in self.sky_cells if self.glyph[n] == 0}
        blank = self._key("snow", 0.5)
        self.solid = [k if k >= 0 else blank for k in self.paper]
        self.inks = [blank if k is None else k for k in self.ink]
        rng = random.Random(24)
        self.stars = [
            (
                rng.random(),
                rng.random() ** 1.25,
                rng.random() ** 3,
                rng.random() * math.tau,
            )
            for _ in range(min(260, w * self.horizon // 34))
        ]
        # A wide, tileable field of cloud density. Only its offset moves.
        source = noise(90)
        self.span = max(160, w * 2)
        self.clouds = []
        blend = 40
        for row in range(self.horizon + 2):
            v = row / max(1, self.horizon)
            line = [
                fbm(source, x * 0.03 + row * 0.05, row * 0.24 + 5)
                for x in range(self.span + blend)
            ]
            for x in range(blend):
                t = x / blend
                line[x] = line[self.span + x] * (1 - t) + line[x] * t
            lift = 0.1 - 0.16 * abs(v - 0.42) - 0.12 * max(0, v - 0.7)
            self.clouds.append([min(1, max(0, c + lift)) for c in line[: self.span]])
        self.grain = [rng.random() for _ in range(1021)]

    # Light. Colors change here and nowhere else.

    def _relight(self, hour, levels, gain, sharp):
        top, middle, low, ambient, direct, self.star_power, self.lamp = daylight(hour)
        _, _, haze, cover, _ = levels
        gloom = max(0.0, cover - 0.25) * 0.75 + haze * 0.35
        self.gloom = gloom
        gray = sum(middle) / 3
        flat = (gray * 0.93, gray * 0.98, gray * 1.08)
        top, middle, low = (lerp(c, flat, gloom * 0.8) for c in (top, middle, low))
        direct = lerp(direct, (0, 0, 0), min(0.92, gloom * 1.15))
        light = lerp(ambient, tuple(sum(ambient) / 3 for _ in range(3)), gloom * 0.4)
        lift = 1 - self.star_power
        self.cloud_color = tuple(
            min(250, v + d * 0.5) * (1 - 0.26 * min(1, gloom) * lift)
            for v, d in zip(lerp(ambient, (236, 240, 248), 0.42 * lift), direct)
        )
        mist = lerp(low, middle, 0.45)
        self.mist = mist
        table = []
        sun = sun_track(hour)
        flatness = 1 - sun[1] if sun else 1
        for name, shade, distance in self.key_list:
            dark, bright, exposure = MATERIALS[NAMES[name]]
            tone = lerp(dark, bright, shade / 15)
            facing = exposure * (0.5 + 0.5 * shade / 15)
            if NAMES[name] == "shade":
                # Low light deepens long shadows, clouds and night soften them.
                contrast = flatness * (sum(direct) / 300)
                facing = 0.3 - 0.3 * min(1, contrast)
            lit = [
                c * min(1.0, (m + d * facing * 0.95) / 262)
                for c, m, d in zip(tone, light, direct)
            ]
            fog = min(0.96, distance / 8 * (0.78 + haze * 0.7) + haze * 0.42)
            table.append(rgb24([v * gain for v in lerp(lit, mist, fog)]))
        papers = [c << 32 for c in table]
        inks = [c << 8 for c in table]
        self.base[:] = [
            papers[p] | inks[i] | g
            for p, i, g in zip(self.solid, self.inks, self.glyph)
        ]
        self.gain = gain
        self._sky(hour, (top, middle, low), direct, gain, sharp)
        self.fog = rgb24([v * gain for v in mist])
        self.flake = rgb24(
            [min(255, v * 1.24 + 34) * gain for v in lerp(light, (255, 255, 255), 0.24)]
        )
        self.steam = rgb24(
            [
                min(255, v * 1.02 + 20) * gain
                for v in lerp(light, WARM, 0.12 * self.lamp)
            ]
        )

    def _sky(self, hour, ramp, direct, gain, sharp):
        top, middle, low = ramp
        w = self.w
        horizon = max(1, self.horizon - 1)
        colors = []
        for row in range(self.horizon + 2):
            t = min(1, row / horizon)
            colors.append(
                lerp(top, middle, smooth(t / 0.62))
                if t < 0.62
                else lerp(middle, low, smooth((t - 0.62) / 0.38))
            )
        self.disc = None
        spread, tint, strength = 0, (0, 0, 0), 0.0
        gray_cover = self.gloom
        for body, track in (("sun", sun_track(hour)), ("moon", moon_track(hour))):
            if not track:
                continue
            t, rise = track
            if body == "moon" and self.star_power < 0.08:
                continue
            x = w * (0.33 + 0.27 * t)
            floor = self.horizon - self.view * 0.085
            y = floor - rise * (floor - self.inset - self.view * 0.075)
            radius = max(1.0, self.view * (0.047 if body == "sun" else 0.041))
            self.disc = (body, x, y, radius)
            if body == "sun":
                low_sun = 1 - rise
                tint = lerp((255, 244, 214), (255, 186, 118), low_sun)
                strength = 0.62 * (1 - min(0.9, gray_cover))
                spread = self.view * (0.17 + 0.3 * low_sun)
            else:
                tint = (112, 134, 188)
                strength = 0.5 * self.star_power * (1 - gray_cover * 0.7)
                spread = self.view * 0.17
        across = down = None
        if self.disc:
            _, x, y, _ = self.disc
            wide = spread * self.aspect * 1.25
            across = [math.exp(-(((i + 0.5 - x) / wide) ** 2)) for i in range(w)]
            down = [
                math.exp(-(((j + 0.5 - y) / spread) ** 2))
                for j in range(self.horizon + 2)
            ]
        dither = 0 if sharp else 26
        grain = self.grain
        shades = []
        for n, i, j in self.sky_cells:
            r, g, b = colors[min(j, self.horizon + 1)]
            if across:
                f = across[i] * down[j] * strength
                r += (tint[0] - r) * f
                g += (tint[1] - g) * f
                b += (tint[2] - b) * f
            if dither:
                d = (grain[(n * 7) % 1021] - 0.5) * dither
                r, g, b = r + d, g + d, b + d
            shades.append(rgb24((r * gain, g * gain, b * gain)))
        self.shades = shades
        self.cloud_ink = rgb24([v * gain for v in self.cloud_color])

    def _compose_sky(self, cover):
        """Drift the clouds, then set the sun or moon behind them."""
        base = self.base
        glyphs = self.glyph
        span = self.span
        cut = 0.8 - cover * 0.62
        ink = self.cloud_ink
        lines = []
        for j, line in enumerate(self.clouds):
            offset = int(self.memory.cloud * (0.55 + 0.45 * j / max(1, self.horizon)))
            offset %= span
            shifted = line[offset:] + line[:offset]
            while len(shifted) < self.w:
                shifted += line
            lines.append(shifted)
        veil = {}
        for (n, i, j), shade in zip(self.sky_cells, self.shades):
            density = (lines[j][i] - cut) * 3.4
            if density > 0:
                part = int(min(0.86, density) * 16)
                veil[n] = part
                color = mix(shade, ink, part)
                glyph = glyphs[n]
                if not glyph and part in (1, 2, 5) and (n * 7919) % 11 < 4:
                    # Wisps break up the outline of a cloud.
                    base[n] = pack(mix(shade, ink, part + 4), color, GLYPH["~"])
                    continue
            else:
                color = shade
                glyph = glyphs[n]
            base[n] = color << 32 | base[n] & 0xFFFFFF00 | glyph
        self.veil = veil
        if self.disc:
            self._disc()

    def _disc(self):
        body, cx, cy, radius = self.disc
        base = self.base
        gain = self.gain
        if body == "sun":
            core = tuple(min(255, 208 + v * 0.7) for v in (90, 60, 10))
            low = 1 - smooth((self.horizon - cy) / max(1, self.view * 0.3))
            core = lerp((255, 246, 206), (255, 176, 92), low)
        else:
            core = lerp((150, 170, 205), (246, 246, 232), self.star_power)
        reach = math.ceil(radius) + 1
        for row in range(round(cy) - reach, round(cy) + reach + 1):
            for col in range(
                round(cx - reach * self.aspect), round(cx + reach * self.aspect) + 1
            ):
                n = row * self.w + col
                if not (0 <= col < self.w and 0 <= row < self.h) or n not in self.open:
                    continue
                dx = (col + 0.5 - cx) / self.aspect
                mask = self._corners(
                    col,
                    row,
                    lambda u, v: math.hypot((u - cx) / self.aspect, v - cy) <= radius,
                )
                if not mask:
                    continue
                color = core
                if body == "moon":
                    # Seas stay fixed to the disc, so the face never shimmers.
                    x, y = dx / radius, (row + 0.5 - cy) / radius
                    sea = math.exp(-(((x + 0.3) ** 2 + (y + 0.2) ** 2) / 0.1))
                    sea += 0.7 * math.exp(-(((x - 0.32) ** 2 + (y - 0.3) ** 2) / 0.07))
                    color = tuple(v * (1 - 0.2 * min(1, sea)) for v in core)
                veil = min(14, self.veil.get(n, 0))
                tint = mix(rgb24([v * gain for v in color]), self.cloud_ink, veil)
                if mask == 15:
                    base[n] = pack(tint, tint, 0)
                elif not self.ascii:
                    base[n] = pack(tint, base[n] >> 32, GLYPH[QUADS[mask]])
                elif mask.bit_count() > 1:
                    base[n] = pack(tint, mix(base[n] >> 32, tint, 9), 0)

    def _reflect(self, clock, enabled):
        """Mirror the finished scene, with a wider wobble near the viewer."""
        base, w = self.base, self.w
        deep = self.water
        body = self.disc
        flare = 0
        if body:
            power = self.star_power if body[0] == "moon" else 0.85
            flare = power * (1 - min(0.9, len(self.veil) / max(1, len(self.sky_cells))))
        shine = rgb24(
            [
                v * self.gain
                for v in (
                    (222, 230, 246) if body and body[0] == "moon" else (255, 216, 150)
                )
            ]
        )
        for row, cells in self.lake:
            depth = row - self.horizon
            source = self.horizon - round(depth * 2.1)
            source = max(0, source)
            wobble = 0.5 + depth * 0.36
            tide = 3 + min(6, depth)
            for n, x in cells:
                wave = math.sin(x * 0.31 + row * 1.9 + clock * 1.1) + 0.6 * math.sin(
                    x * 0.13 - row * 0.8 - clock * 0.7
                )
                glyph = 0
                if enabled:
                    col = min(w - 1, max(0, x + int(wave * wobble)))
                    cell = base[source * w + col]
                    color = cell >> 32
                    if GLYPH["▁"] + 3 <= cell & 255 <= GLYPH["█"]:
                        color = cell >> 8 & 0xFFFFFF
                    color = mix(color, deep, tide)
                    if body and flare > 0.08:
                        gap = abs(x + 0.5 - body[1])
                        lane = body[3] * self.aspect * (0.55 + depth * 0.3)
                        if gap < lane and wave > gap / lane * 1.9 - 0.75:
                            color = mix(
                                color, shine, int(flare * 11 * (1 - gap / lane * 0.6))
                            )
                            glyph = GLYPH["~"]
                else:
                    color = deep
                if not glyph and wave > 1.18:
                    glyph = GLYPH["-" if depth < 3 else "~"]
                ink = mix(color, self.fog, 6)
                edge = self.glyph[n]
                if edge:
                    base[n] = color << 32 | base[n] & 0xFFFFFFFF
                else:
                    base[n] = pack(ink, color, glyph)

    # Motion. Reactions are eased here from the state of the real harness.

    def _feel(self, dt, options):
        m = self.memory
        state = self.react.state if options["reactive"] else "IDLE"
        if state != m.state:
            if state == "SUCCESS":
                m.flash = 1.0
                if self.star_power > 0.4 and options["winter_meteors"]:
                    self._launch()
            elif state == "ERROR":
                m.flicker = 1.0
            m.state = state
        glow, draft, lights, amber = {
            "THINKING": (1.3, 1.45, 1.0, 0.0),
            "EXECUTING": (1.15, 2.1, 2.6, 0.0),
            "STREAMING": (0.9, 0.7, 0.5, 0.0),
            "WAITING FOR APPROVAL": (0.95, 1.0, 0.8, 1.0),
        }.get(state, (1.0, 1.0, 1.0, 0.0))
        rate = 1 - math.exp(-dt * (0.9 if state == "CANCELLED" else 1.8))
        m.glow += (glow - m.glow) * rate
        m.draft += (draft - m.draft) * rate
        m.lights += (lights - m.lights) * rate
        m.amber += (amber - m.amber) * (1 - math.exp(-dt * 5))
        m.flash *= math.exp(-dt * 2.2)
        m.flicker *= math.exp(-dt * 2.6)
        m.clock += dt
        m.twinkle += dt * m.lights * options["speed"]
        m.smoke += dt * (0.055 + 0.035 * m.draft)
        # Rarely, and only when nothing else is happening.
        m.quiet -= dt
        if m.quiet <= 0:
            m.quiet = m.rng.uniform(35, 95)
            if self.star_power > 0.5 and options["winter_meteors"] and state == "IDLE":
                self._launch()

    def _launch(self):
        m = self.memory
        if m.meteor is None:
            m.meteor = [0.0, m.rng.uniform(0.4, 0.86), m.rng.uniform(0.02, 0.3)]

    def sample(self, buf, clock, power, activity, *, progress=0, options=None, jets=0):
        m = self.memory
        dt = self.dt
        still = self.still
        m.climate.step(dt, options, still=still)
        climate = m.climate
        levels = list(climate.levels)
        levels[3] = min(1.0, levels[3] * options["winter_clouds"])
        if not hasattr(self, "star_power"):
            self.star_power = daylight(climate.hour)[5]
        self._feel(dt, options)
        bright = options["intensity"]
        calm = options["chat_intensity"] ** 0.62
        gain = bright + (calm - bright) * progress
        sharp = self.mode == "truecolor"
        look = (
            round(climate.hour * 40),
            round(gain * 80),
            *(round(v * 24) for v in levels[2:4]),
        )
        fresh = look != self.lit
        if fresh:
            self.lit = look
            self._relight(climate.hour, levels, gain, sharp)
            self.water = rgb24([v * gain for v in lerp((12, 34, 62), self.mist, 0.24)])
        wind = climate.wind * options["winter_wind"]
        m.cloud += (
            dt * levels[4] * options["speed"] * (0.5 + 0.5 * options["winter_wind"])
        )
        m.sway += dt * wind
        drift = int(m.cloud * 2)
        if fresh or drift != self.cloud_step:
            self.cloud_step = drift
            self._compose_sky(levels[3])
            fresh = True
        ripple = int(m.clock * 5)
        if self.lake and (fresh or ripple != self.ripple_step):
            self.ripple_step = ripple
            self._reflect(m.clock, options["winter_reflections"])
        buf[:] = self.base
        self._stars(buf, m.clock, options)
        if options["winter_meteors"]:
            self._meteor(buf, dt)
        else:
            m.meteor = None
        self._lamps(buf, m, options)
        if options["winter_smoke"] and self.chimney:
            self._smoke(buf, m, wind)
        self._snow(buf, dt, levels[0], wind, options, progress)

    def _stars(self, buf, clock, options):
        if self.star_power < 0.06 or not options["stars"]:
            return
        marks = [GLYPH[c] for c in (".·*✦" if not self.ascii else "..*+")]
        w = self.w
        reach = self.horizon - 1
        for x, y, size, phase in self.stars:
            i = int((x * w + clock * 0.045) % w)
            n = int(y * reach) * w + i
            if n not in self.open or self.veil.get(n, 0) > 5:
                continue
            blink = 0.72 + 0.28 * math.sin(phase + clock * (0.6 + size))
            part = int(16 * self.star_power * blink * (0.38 + 0.62 * size))
            if part < 2:
                continue
            cell = buf[n]
            if (
                self.disc
                and math.hypot(
                    (i - self.disc[1]) / self.aspect, y * reach - self.disc[2]
                )
                < self.disc[3] + 1
            ):
                continue
            tint = 0xFFF1D6 if phase < 2 else 0xD8E6FF
            tint = mix(0, tint, int(16 * min(1, self.gain * 1.15)))
            mark = marks[
                0 if size < 0.2 else 1 if size < 0.5 else 2 if size < 0.86 else 3
            ]
            buf[n] = pack(mix(cell >> 32, tint, part), cell >> 32, mark)

    def _meteor(self, buf, dt):
        m = self.memory
        if m.meteor is None:
            return
        m.meteor[0] += dt
        age, x, y = m.meteor
        if age > 1.5:
            m.meteor = None
            return
        head = age / 1.05
        fade = 1 - smooth((age - 0.7) / 0.8)
        for i in range(14):
            t = head - i * 0.021
            if not 0 <= t <= 1:
                continue
            col = int((x - t * 0.3) * self.w)
            row = int((y + t * 0.22) * self.horizon) + self.inset // 2
            n = row * self.w + col
            if 0 <= col < self.w and n in self.open:
                part = int(16 * fade * (1 - i / 14))
                mark = GLYPH["*" if i == 0 else "/" if i > 9 else "-"]
                buf[n] = pack(mix(buf[n] >> 32, 0xFFF6DC, part), buf[n] >> 32, mark)

    def _lamps(self, buf, m, options):
        """Windows, spilled light, garlands and the porch share one circuit."""
        t = m.clock
        cut = 1.0
        if m.flicker > 0.12:
            cut = 0.35 if int(t * 13) % 3 == 0 else 0.85
        breath = 0.05 * math.sin(t * 1.3) + 0.03 * math.sin(t * 3.7 + 1)
        if m.state in ("THINKING", "EXECUTING"):
            breath += 0.1 * math.sin(t * 2.4)
        lamp = self.lamp
        room = min(1.0, (0.3 + 0.62 * lamp) * (m.glow + breath) + 0.4 * m.flash) * cut
        night = self.gain
        glass = rgb24([v * night * 0.55 for v in (62, 74, 92)])
        for n, fall, phase, cross in self.panes:
            local = room * fall * (1 + 0.07 * math.sin(t * 0.9 + phase))
            hot = tuple(v * min(1, night * 1.3) for v in lerp(WARM, GLOW, local * fall))
            color = mix(glass, rgb24(hot), int(min(1, local) * 16))
            buf[n] = pack(0x3A2012, color, GLYPH["|"] if cross else 0)
        spill = int(16 * min(1, lamp * lamp * 0.66 * room + 0.2 * m.flash))
        if spill:
            warm = rgb24([v * min(1, night * 1.1) for v in WARM])
            for n, level in self.warm.items():
                cell = buf[n]
                part = int(spill * level * 0.8)
                if part:
                    buf[n] = mix(cell >> 32, warm, part) << 32 | cell & 0xFFFFFFFF
        if options["winter_lights"]:
            shine = (0.34 + 0.66 * lamp) * cut
            for n, color, phase, star in self.bulbs:
                pulse = 0.68 + 0.32 * math.sin(m.twinkle * 1.5 + phase)
                if star:
                    pulse = 0.85 + 0.15 * math.sin(m.twinkle + phase)
                level = min(1.0, shine * pulse * min(1.2, night + 0.45))
                cell = buf[n]
                paper = mix(cell >> 32, color, int(level * 5))
                mark = "*" if star or self.ascii else "•"
                buf[n] = pack(
                    mix(cell >> 32, color, 3 + int(level * 13)), paper, GLYPH[mark]
                )
        for n in self.porch:
            wave = 0.72 + 0.28 * math.sin(t * 3.1)
            level = max(lamp * 0.65 * cut, m.amber * wave)
            cell = buf[n]
            buf[n] = pack(
                rgb24(EMBER), mix(cell >> 32, rgb24(EMBER), int(level * 13)), GLYPH["o"]
            )
            if m.amber > 0.05:
                # The doorway itself pulses while an answer is pending.
                part = int(m.amber * wave * 15)
                for row in range(1, 4):
                    for col in range(-3 - row, 4 + row):
                        k = n + row * self.w + col
                        if 0 <= n % self.w + col < self.w and k < len(buf):
                            cell = buf[k]
                            fade = max(0, part - abs(col) - row)
                            buf[k] = (
                                mix(cell >> 32, rgb24(EMBER), fade) << 32
                                | cell & 0xFFFFFFFF
                            )

    def _smoke(self, buf, m, wind):
        """Stateless puffs along a bending column that widens and thins out."""
        x0, y0, radius = self.chimney
        w = self.w
        rise = max(4.0, self.view * 0.36)
        total = min(PUFFS, int(26 + 12 * m.draft))
        marks = "%&oo*~~.." if self.ascii else "▒%&oo*~~·"
        for i in range(total):
            age = m.smoke + i / total
            turn = math.floor(age)
            age -= turn
            seed = (i * 131 + turn * 57) % 997 / 997
            lift = age**0.82
            sway = math.sin(m.clock * 0.5 + age * 5 + seed * 2) * age * 1.6
            x = x0 + wind * self.aspect * rise * 0.95 * age**1.45 + sway
            spread = radius * 0.5 + age * rise * 0.2
            x += (seed - 0.5) * 2 * spread
            y = y0 - lift * rise + (seed * 7 % 1 - 0.5) * age * 1.8
            col, row = math.floor(x), math.floor(y)
            if not (0 <= col < w and 0 <= row < self.h):
                continue
            n = row * w + col
            strength = (1 - age) ** 1.25 * min(1, age * 14 + 0.45)
            part = int(strength * (9 + 2.4 * m.draft))
            if part < 1:
                continue
            cell = buf[n]
            paper = mix(cell >> 32, self.steam, part * 2 // 3)
            mark = marks[min(len(marks) - 1, int(age * len(marks)))]
            buf[n] = pack(mix(paper, self.steam, min(16, part + 3)), paper, GLYPH[mark])

    def _snow(self, buf, dt, amount, wind, options, progress):
        """Independent flakes in three depths. Scenery hides the far layers."""
        m = self.memory
        rng = m.rng
        w, h = self.w, self.h
        flakes = m.flakes
        dense = amount * options["winter_snow"] * (1 - 0.35 * progress)
        want = min(FLAKES, int(w * h * 0.034 * dense))
        if not flakes and want and m.clock < 1:
            # Start mid-fall. Later changes enter only from above.
            flakes.extend(self._flake(rng, rng.random()) for _ in range(want))
        elif len(flakes) < want:
            for _ in range(min(want - len(flakes), 1 + int(want * dt * 0.35))):
                flakes.append(self._flake(rng, rng.uniform(-0.12, 0)))
        speed = options["winter_snow_speed"] * (0.8 + 0.55 * amount**0.5)
        tone = [mix(self.fog, self.flake, p) for p in (9, 13, 16)]
        gale = wind > 0.62
        marks = (".", ".:'", "*o+" if not gale else "*-~")
        if not self.ascii:
            marks = ("·", ".·'", "*•+" if not gale else "*-~")
        glyphs = [[GLYPH[c] for c in group] for group in marks]
        fall = dt * speed * 22 / max(12, h)
        push = dt * wind * 0.17
        kept = []
        surplus = len(flakes) - want
        for flake in flakes:
            x, y, layer, pace, phase, look = flake
            y += fall * pace
            x += push * pace + dt * 0.006 * math.sin(phase + m.clock * (0.6 + look))
            if y >= 1:
                if surplus > 0:
                    surplus -= 1
                    continue
                flake[:] = self._flake(rng, rng.uniform(-0.06, 0), layer)
                kept.append(flake)
                continue
            flake[0], flake[1] = x % 1, y
            kept.append(flake)
            if y < 0:
                continue
            n = int(y * h) * w + int(flake[0] * w)
            if self.near[n] > layer + (layer == 2):
                continue
            cell = buf[n]
            group = glyphs[layer]
            paper = cell >> 32
            buf[n] = pack(tone[layer], paper, group[int(look * len(group))])
        flakes[:] = kept

    @staticmethod
    def _flake(rng, y, layer=None):
        if layer is None:
            layer = rng.choices((0, 1, 2), (5, 4, 2.4))[0]
        pace = ((0.13, 0.22), (0.26, 0.42), (0.5, 0.78))[layer]
        return [
            rng.random(),
            y,
            layer,
            rng.uniform(*pace),
            rng.random() * math.tau,
            rng.random(),
        ]
