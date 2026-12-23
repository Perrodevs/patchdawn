"""Falling code, a living network, floating islands and a pixel aquarium."""

import math

from continuum_code.worlds.engine.cell_color import GLYPH, mix
from continuum_code.worlds.gallery.canvas import (
    RAND,
    Scene,
    chance,
    cloud,
    ease,
    noise,
    ramp,
    sky_stops,
    sun,
)

TAU = 2 * math.pi
# Shapes that the falling symbols draw after a finished task.
FIGURES = (
    (
        " ooo   ooo ",
        "ooooo ooooo",
        "ooooooooooo",
        "ooooooooooo",
        " ooooooooo ",
        "  ooooooo  ",
        "   ooooo   ",
        "    ooo    ",
        "     o     ",
    ),
    (
        "          oo",
        "         ooo",
        "        ooo ",
        "       ooo  ",
        "oo    ooo   ",
        "ooo  ooo    ",
        " oooooo     ",
        "  oooo      ",
        "   oo       ",
    ),
    (
        "     o     ",
        "    ooo    ",
        "    ooo    ",
        "ooooooooooo",
        "  ooooooo  ",
        "   ooooo   ",
        "  ooooooo  ",
        " ooo   ooo ",
        " o       o ",
    ),
    (
        "  ooooooo  ",
        " o       o ",
        "o  o   o  o",
        "o  o   o  o",
        "o         o",
        "o o     o o",
        "o  ooooo  o",
        " o       o ",
        "  ooooooo  ",
    ),
)
SYMBOLS = tuple(GLYPH[c] for c in "+*=~<>[]{}()$&%#@!/\\|^:;ovxwMWYTi-_")


class CodeRain(Scene):
    seed = 101

    def build(self):
        self.gradient((0x050410, 0x07061A, 0x0A0820))
        w, h = self.w, self.h
        if self.opt["nebula"]:
            for y in range(h):
                for x in range(w):
                    part = int(26 * (cloud(x / 38, y / 30, 5, 3) - 0.42))
                    if part > 0:
                        i = y * w + x
                        self.base[i] = mix(self.base[i], 0x3A1A6A, part, 32)
        self.hues = ramp((0x24E0C8, 0x4C8CFF, 0xB05CFF, 0xFF5CB8, 0xFFA05C), w)
        self.drops = [
            (
                2.4 + 7 * self.rng.random() ** 1.6,
                7 + int(17 * self.rng.random()),
                self.rng.random() * 400,
            )
            for _ in range(w)
        ]

    def paint(self, px, t):
        w, rows, first = self.w, self.rows, self.top // 2
        marks = self.marks
        span = rows - first
        share = min(0.95, 0.74 * (0.3 + 0.7 * self.amount) + 0.2 * self.mood.heat)
        for x, (speed, tail, start) in enumerate(self.drops):
            if RAND[x * 7 % 4096] > share:
                continue
            total = span + tail + 6
            fall = t * speed + start
            head = int(fall % total)
            lap = int(fall // total)
            hue = self.hues[x]
            for n in range(tail):
                y = head - n
                if not 0 <= y < span:
                    continue
                seed = (x * 131 + y * 17 + lap * 7) % 4096
                # Some symbols change while they fade.
                turn = int(t * 1.2 + RAND[seed] * 9) if RAND[seed] > 0.8 else 0
                glyph = SYMBOLS[int(RAND[(seed + turn * 37) % 4096] * len(SYMBOLS))]
                if n == 0:
                    color = 0xF4FFFC
                else:
                    level = 1 + 5 * (tail - n) // tail
                    color = mix(0x0C0A20, hue, 4 + level * 2)
                marks[(first + y) * w + x] = glyph, color
        age = self.mood.since_win
        if age < 4.2:
            self._figure(t, ease(age / 0.7) * (1 - ease((age - 3.0) / 1.2)))

    def _figure(self, t, shown):
        art = FIGURES[self.mood.wins % len(FIGURES)]
        w, first = self.w, self.top // 2
        size = max(
            1, min((self.rows - first - 4) // len(art), w // 2 // len(art[0]) // 2)
        )
        left = (w - len(art[0]) * size * 2) // 2
        top = first + (self.rows - first - len(art) * size) // 2
        for j, text in enumerate(art):
            for i, char in enumerate(text):
                if char == " ":
                    continue
                for b in range(size):
                    for a in range(size * 2):
                        x, y = left + i * size * 2 + a, top + j * size + b
                        seed = (x * 53 + y * 311) % 4096
                        if RAND[seed] < shown and 0 <= x < w and 0 <= y < self.rows:
                            glyph = SYMBOLS[
                                int(RAND[(seed + int(t * 2)) % 4096] * len(SYMBOLS))
                            ]
                            self.marks[y * w + x] = (
                                glyph,
                                mix(self.hues[x], 0xFFFFFF, 9),
                            )


def activity(react):
    """Reading, writing, testing or idle, from what the program reports."""
    if react.state == "EXECUTING":
        return "test"
    if react.state == "THINKING":
        from continuum_code.memory import observations

        return "write" if observations.writing() else "read"
    return ""


AREAS = {"read": 0x4CB4FF, "write": 0x4CFFA0, "test": 0xFFB84C}


class Network(Scene):
    """Nerve cells. Blue parts read, green parts write and gold parts test."""

    seed = 42

    def build(self):
        self.gradient((0x04050F, 0x070A1A, 0x0B0A20))
        self.scatter(60)
        rng = self.rng
        count = max(30, int(88 * min(1.8, 0.4 + 0.6 * self.amount)))
        self.nodes = []
        while len(self.nodes) < count:
            x, y, z = (rng.uniform(-1, 1) for _ in range(3))
            if x * x + y * y + z * z > 1:
                continue
            if any(
                (x - a) ** 2 + (y - b) ** 2 + (z - c) ** 2 < 0.03
                for a, b, c, _ in self.nodes
            ):
                count -= 0.02
                continue
            area = "read" if y < -0.22 else "write" if y < 0.3 else "test"
            self.nodes.append((x, y, z, area))
        edges = set()
        for i, (x, y, z, _) in enumerate(self.nodes):
            near = sorted(
                range(len(self.nodes)),
                key=lambda j, p=(x, y, z): sum(
                    (u - v) ** 2 for u, v in zip(p, self.nodes[j])
                ),
            )
            for j in near[1:4]:
                edges.add((min(i, j), max(i, j)))
        self.edges = sorted(edges)
        self.power = self.mood.store.setdefault("areas", dict.fromkeys(AREAS, 0.0))

    def advance(self, dt, still):
        super().advance(dt, still)
        now = "" if still or not self.opt["reactive"] else activity(self.react)
        blend = 1 - math.exp(-max(0, min(0.25, dt)) * 3)
        for area in self.power:
            self.power[area] += ((area == now) - self.power[area]) * blend

    def paint(self, px, t):
        self.twinkle(px, t)
        w, h, top = self.w, self.h, self.top
        a = t * 0.09
        c, s = math.cos(a), math.sin(a)
        rx, ry = min(w * 0.36, (h - top) * 0.95), (h - top) * 0.44
        cx, cy = w / 2, top + (h - top) / 2
        spots = []
        for x, y, z, area in self.nodes:
            u, v = x * c - z * s, x * s + z * c
            sway = 0.015 * math.sin(t * 0.6 + x * 9)
            depth = 1.0 + 0.22 * v
            spots.append((cx + u * rx * depth, cy + (y + sway) * ry * depth, v, area))
        power = self.power
        for i, j in self.edges:
            p, q = spots[i], spots[j]
            depth = (p[2] + q[2]) / 4 + 0.5
            level = power[p[3]]
            color = mix(0x4A5A9A, AREAS[p[3]], int(6 + 10 * level))
            self.line(px, p[0], p[1], q[0], q[1], color, 8 + 16 * depth + 12 * level)
        for n, (i, j) in enumerate(self.edges):
            area = self.nodes[i][3]
            level = power[area]
            speed = 0.35 + 0.3 * chance(n, 1)
            turn = t * speed + chance(n, 2) * 9
            lap = int(turn)
            # Few impulses at rest, and a stream in the part that works.
            if chance(n, lap, 3) > 0.13 + 0.75 * level:
                continue
            k = turn - lap
            if chance(n, 4) > 0.5:
                i, j = j, i
            p, q = spots[i], spots[j]
            for step in range(5):
                m = k - step * 0.05
                if m < 0:
                    break
                x, y = p[0] + (q[0] - p[0]) * m, p[1] + (q[1] - p[1]) * m
                if step == 0:
                    self.light(px, x, y, 3, AREAS[area], 0.8)
                    self.dot(px, x, y, 0xFFFFFF)
                else:
                    self.dot(px, x, y, AREAS[area], 50 - 10 * step)
        for n, (x, y, z, area) in sorted(enumerate(spots), key=lambda v: v[1][2]):
            level = power[area]
            beat = 0.5 + 0.5 * math.sin(t * (0.7 + chance(n, 5)) + n)
            glow = 0.3 + 0.18 * beat + 0.4 * level * beat + 0.15 * z
            self.light(px, x, y, 4 if z > 0.2 else 3, AREAS[area], glow, 1.6)
            self.dot(px, x, y, mix(AREAS[area], 0xFFFFFF, int(6 + 8 * beat)))


class Islands(Scene):
    seed = 13
    daylight = True

    def build(self):
        w, h, top = self.w, self.h, self.top
        span = h - top
        light, warm = sun(self.hour)
        self.day = light
        self.gradient(sky_stops(self.hour))
        if light < 0.4:
            self.scatter(230, int(top + span * 0.6))
        x, y = w * 0.86, top + span * 0.18
        self.light(self.base, x, y, max(9, h * 0.2), 0xFFF0C0, 0.5, 1.8)
        self.ball(self.base, x, y, max(2.6, h * 0.055), 0xFFF8DC)
        dark = 8 - round(8 * light)
        self.lit = lambda c: mix(mix(c, 0x0A1034, dark), 0xFF9A5C, round(warm * 3))
        big = min(w * 0.24, span * 0.62)
        # center, height, half width, seed, castle
        self.islands = [
            self._island(w * 0.44, top + span * 0.52, big, 1, True),
            self._island(w * 0.13, top + span * 0.4, big * 0.5, 2, False),
            self._island(w * 0.78, top + span * 0.62, big * 0.6, 3, False),
        ]
        if w > 130:
            self.islands.append(
                self._island(w * 0.66, top + span * 0.24, big * 0.28, 4, False)
            )

    def _island(self, cx, cy, half, seed, castle):
        """Collect the pixels once. The island floats, so it moves as a whole."""
        out = {}
        lit = self.lit

        def put(x, y, color):
            out[round(x), round(y)] = lit(color)

        reach = int(half)
        for dx in range(-reach, reach + 1):
            side = abs(dx) / half
            deep = (
                half
                * 0.95
                * (1 - side**1.4)
                * (0.55 + 0.75 * cloud(dx / 5, seed, 21, 3))
            )
            hill = 2.2 * noise(dx / 7, seed, 22) * (1 - side)
            for y in range(int(-hill), int(deep) + 1):
                grain = noise(dx / 2.2, y / 3.2, 23 + seed)
                if y < 2 - hill + 2 * grain:
                    color = mix(0x4C9A44, 0x9AD45C, int(16 * grain))
                else:
                    color = mix(
                        0x4A3A44, 0x9A7A64, int(16 * grain * (1 - 0.4 * dx / half))
                    )
                put(dx, y, color)
            if chance(dx, seed, 24) > 0.93 and deep > 4:
                for vine in range(int(6 * chance(dx, seed, 25))):
                    put(dx, deep + vine, 0x3F7A3C)
        for n in range(int(half * 0.32)):
            x = (chance(n, seed, 26) * 1.7 - 0.85) * half
            if castle and abs(x) < half * 0.5:
                continue
            tall = 3 + 4 * chance(n, seed, 27)
            for up in range(int(tall)):
                put(x, -1 - up, 0x5A4030)
            for dy in range(-3, 3):
                for dx in range(-3, 4):
                    if dx * dx + dy * dy < 7 + 3 * chance(n, dx, dy):
                        put(x + dx, -tall - 1 + dy, mix(0x2F7A3A, 0x8CCB58, 8 - 3 * dy))
        if castle:
            unit = max(2, int(half * 0.1))
            wall, roof = 0xD8D0C8, 0x5A4AA8
            for at, high, wide in (
                (0.4, 6.2, 1.1),
                (-1.9, 4.4, 0.8),
                (0, 2.6, 3.2),
                (-4, 3.4, 0.9),
                (4, 3.0, 0.9),
            ):
                left, right = int(at * unit - wide * unit), int(at * unit + wide * unit)
                level = int(high * unit)
                for x in range(left, right + 1):
                    for up in range(level):
                        put(
                            x,
                            -1 - up,
                            mix(
                                wall,
                                0x7A7088,
                                int(12 * (x - left) / (right - left + 1)),
                            ),
                        )
                    if wide >= 3 and x % 2 == 0:
                        put(x, -1 - level, wall)
                if wide < 3:
                    size = right - left + 3
                    mid = (left + right) // 2
                    for up in range(size):
                        for x in range(size // 2 - up // 2 + 1):
                            put(mid + x, -1 - level - up, roof)
                            put(mid - x, -1 - level - up, mix(roof, 0xFFFFFF, 3))
                    window = 0xFFD27A if self.day < 0.45 else 0x3A3450
                    for up in range(3, level - 1, 4):
                        out[mid, -1 - up] = window
            for dy in range(3):
                for dx in range(-1, 2):
                    put(dx, -1 - dy, 0x3A2A28)
        return cx, cy, half, seed, list(out.items())

    def paint(self, px, t):
        self.twinkle(px, t)
        w, h, top = self.w, self.h, self.top
        span = h - top
        lit = self.lit
        self._clouds(px, t, 0.24, 0.03, 0.45)
        for n in range(1 + w // 100):
            self._dragon(px, t, n, span)
        for cx, cy, half, seed, cells in self.islands:
            y0 = round(cy + 1.7 * math.sin(t * 0.35 + seed * 2))
            x0 = round(cx)
            fall = x0 + int(half * (0.72 if seed % 2 else -0.7))
            foam, deep = lit(0xE8FAFF), lit(0x6AB8E0)
            for n in range(int(span * 0.7)):
                spread = 1 + n * 0.035
                for a in range(-int(spread), int(spread) + 1):
                    shade = noise(a + seed * 9, n / 3 - t * 3.2, 41)
                    part = 58 * (1 - n / (span * 0.7)) ** 0.8
                    self.dot(px, fall + a, y0 + n, foam if shade > 0.52 else deep, part)
            for (dx, dy), color in cells:
                a, b = x0 + dx, y0 + dy
                if 0 <= a < w and 0 <= b < h:
                    px[b * w + a] = color
            self.rect(px, fall - 1, y0 - 1, 3, 2, deep)
        for n in range(8):
            a = t * (1.2 + chance(n, 51)) * 1.4 + n * 9
            x = (n * 5 + t * 2.4 + w * 0.3) % (w + 20) - 10
            y = top + span * (0.2 + 0.03 * n) + 2 * math.sin(t * 0.4 + n)
            up = math.sin(a * 2) > 0
            bird = lit(0x283048)
            self.dot(px, x, y, bird)
            self.dot(px, x - 1, y - (1 if up else 0), bird)
            self.dot(px, x + 1, y - (1 if up else 0), bird)
        self._clouds(px, t, 0.13, 0.08, 0.92)

    def _clouds(self, px, t, depth, speed, part):
        w, h = self.w, self.h
        high = (h - self.top) * depth
        shade = self.lit(0xF4F6FF)
        low = self.lit(0xB8C4E4)
        for x in range(w):
            v = cloud(x / 24 + t * speed, depth * 40, 61, 3)
            y0 = int(h - high * (0.25 + 1.25 * v))
            for y in range(max(0, y0), h):
                i = y * w + x
                deep = min(16, (y - y0) * 2)
                px[i] = mix(px[i], mix(shade, low, deep), int(64 * part), 64)

    def _dragon(self, px, t, n, span):
        w = self.w
        way = 1 if n % 2 == 0 else -1
        lap = (t * (3.4 + n) + 50 + n * 130) % (w + 70) - 35
        x = lap if way > 0 else w - lap
        y = self.top + span * (0.16 + 0.14 * n) + 5 * math.sin(t * 0.3 + n)
        skin = self.lit((0x8A2A3A, 0x2A5A6A)[n % 2])
        wing = mix(skin, self.lit(0xF0A070), 6)
        beat = math.sin(t * 2.6 + n)
        for m in range(17):
            a = x - way * m
            b = y + 1.6 * math.sin(t * 1.6 - m * 0.42) * (0.2 + m / 14)
            self.dot(px, a, b, skin)
            if 3 < m < 10:
                self.dot(px, a, b + 1, skin)
            if 4 <= m <= 8:
                reach = (7 - abs(m - 5) * 1.3) * (0.35 + 0.65 * abs(beat))
                for up in range(int(reach) + 1):
                    lift = -up if beat > -0.2 else up
                    self.dot(px, a - way * up * 0.5, b + lift, wing)
        self.rect(px, x + (0 if way > 0 else -2), y - 1, 3, 2, skin)
        self.dot(px, x + way, y - 1, 0xFFD040)
        if self.mood.since_win < 2.5:
            for m in range(12):
                part = 60 * (1 - m / 12) * (1 - self.mood.since_win / 2.5)
                for side in range(-m // 4, m // 4 + 1):
                    self.dot(px, x + way * (3 + m), y + side, 0xFFB040, part)


PETS = (
    ("  bb   ", "bbwbb b", "kbwbbbb", "bbwbb b", "  bb   "),
    ("  y    ", " yyy  y", "kyyyyyy", " yyy  y", "  y    "),
    (" rrr r ", "krwrrrr", " rrr r "),
    ("  g  ", " ggg ", "kgpgg", " gpg ", "  g  "),
    ("vv v", "kvvv", "vv v"),
)
SHADES = {
    "b": 0x3FA0F0,
    "w": 0xFFFFFF,
    "k": 0x181828,
    "y": 0xFFD23F,
    "r": 0xFF6A4A,
    "g": 0x5CE08A,
    "p": 0xE05CC0,
    "v": 0xC08AFF,
}
CASTLE = (
    "s s s   s s s",
    "sssss   sssss",
    " sds     sds ",
    " sssssssssss ",
    " sssssdsssss ",
    " ssssdddssss ",
    " ssssdddssss ",
)
CHEST = (" tttttt ", "tttgtttt", "gggggggg", "tttggttt", "tttttttt")
SNAIL = ("  oo ", " oioo", "eeooo", "eeeee")


class Aquarium(Scene):
    """Large pixels and few of them, so it stays light on slow computers."""

    seed = 8

    def build(self):
        self.size = 2 if self.w >= 90 and self.h - self.top >= 40 else 1
        z = self.size
        w, h = self.w // z, self.h // z
        self.cols, self.lines = w, h
        self.sky = self.top // z
        self.surface = self.sky + 3
        self.floor = h - 4
        shades = ramp((0x2A9AD0, 0x1C74B4, 0x145694, 0x0E3C74), 7)
        for y in range(h):
            if y < self.surface:
                color = 0x1A1626
            elif y >= self.floor:
                color = 0xD0B070
            else:
                color = shades[
                    7 * (y - self.surface) // max(1, self.floor - self.surface)
                ]
            self.rect(self.base, 0, y * z, self.w, z, color)
        for x in range(w):
            for y in range(self.floor, h):
                v = chance(x, y, 3)
                if v > 0.6:
                    color = 0xB8904E if v < 0.8 else 0xE8D098 if v < 0.93 else 0x7A9AB0
                    self.block(self.base, x, y, color)
        stone = {"s": 0x8A7AA8, "d": 0x3A2E58}
        self.art(self.base, int(w * 0.62), self.floor - 7, CASTLE, stone)
        self.plants = [
            (
                int(w * chance(n, 5)),
                4 + int((self.floor - self.surface) * 0.55 * chance(n, 6)),
                (0x2FA04C, 0x5CC858, 0xC04A7A)[n % 3],
            )
            for n in range(5 + w // 8)
        ]
        self.chest = int(w * 0.24)

    def block(self, px, x, y, color):
        z = self.size
        if z == 1:
            self.dot(px, x, y, color)
        else:
            self.rect(px, x * z, y * z, z, z, color)

    def art(self, px, x, y, rows, colors, flip=False):
        z = self.size
        self.sprite(px, x * z, y * z, rows, colors, flip, z)

    def paint(self, px, t):
        # Eight steps per second suit the old style and send little text.
        t = math.floor(t * 8) / 8
        w = self.cols
        floor, surface = self.floor, self.surface
        for x in range(w):
            wave = math.sin(x * 0.5 + t * 1.4) + math.sin(x * 0.23 - t)
            if wave > 0.5:
                self.block(px, x, surface - 1, 0x7CD4F4)
            self.block(px, x, surface, 0xC8F4FF if wave > 0 else 0x5CC0EC)
        for x, tall, color in self.plants:
            for up in range(tall):
                bend = round(math.sin(t * 0.8 + x + up * 0.45) * min(1.4, up * 0.2))
                self.block(px, x + bend, floor - 1 - up, color)
                if up % 3 == 1:
                    self.block(
                        px,
                        x + bend + (1 if up % 2 else -1),
                        floor - 1 - up,
                        mix(color, 0xFFFFFF, 3),
                    )
        # The chest opens now and then, and always after a success.
        lap = t % 14
        opened = lap < 4 or self.mood.since_win < 5
        colors = {"t": 0x8A5028, "g": 0xFFC83C}
        self.art(
            px,
            self.chest,
            floor - 5,
            CHEST[1 if opened else 0 :] if not opened else CHEST[2:],
            colors,
        )
        if opened:
            self.art(px, self.chest, floor - 9, (CHEST[0], CHEST[1]), colors)
            self.art(px, self.chest + 1, floor - 6, ("gggggg",), {"g": 0xFFE88A})
        for n in range(14):
            age = (t * 0.17 + n / 14) % 1
            if not opened and age < 0.5:
                continue
            x = self.chest + 4 + round(1.6 * math.sin(age * 15 + n))
            y = floor - 6 - int(age * (floor - surface - 7))
            self.block(px, x, y, 0xD8F8FF)
        for n in range(4 + w // 14):
            art = PETS[n % len(PETS)]
            speed = 1.4 + 2.6 * chance(n, 11)
            room = w - len(art[0]) - 2
            way = (
                chance(n, 12) * room * 2 + t * speed * (1 + self.mood.heat * 0.4)
            ) % (2 * room)
            right = way < room
            x = 1 + int(way if right else 2 * room - way)
            y = surface + 3 + (floor - surface - 11) * chance(n, 13)
            y += round(1.3 * math.sin(t * 0.6 + n * 2))
            self.art(px, x, int(y), art, SHADES, right)
        x = int((t * 0.35) % (2 * w))
        crawl = {"o": 0xC87A4A, "i": 0x8A4A2A, "e": 0xE8C890}
        self.art(px, x if x < w else 2 * w - x, floor - 4, SNAIL, crawl, x < w)
        age = self.mood.since_win
        if age < 6:
            for n in range(26):
                y = surface + int(age * (2 + 2 * RAND[n]))
                if y < floor:
                    self.block(px, int(w * (0.3 + 0.4 * RAND[n + 60])), y, 0xFFB060)
        for x in (0, w - 1):
            self.rect(
                px, x * self.size, self.sky * self.size, self.size, self.h, 0x9AD8F0
            )
