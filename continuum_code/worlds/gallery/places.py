"""A neon city, a retro sunset, a Japanese garden and a night train."""

import math

from continuum_code.worlds.engine.cell_color import mix
from continuum_code.worlds.gallery.canvas import (
    RAND,
    Scene,
    chance,
    cloud,
    noise,
    ramp,
    sky_stops,
    sun,
)

TAU = 2 * math.pi
NEON = (0xFF3FA4, 0x35E8FF, 0xFFC23D, 0x8A5CFF, 0x4DFF9E, 0xFF5B4D)


class City(Scene):
    seed = 2077

    def build(self):
        w, h, top = self.w, self.h, self.top
        self.street = street = top + int((h - top) * 0.78)
        self.gradient((0x07061A, 0x150B33, 0x3A1550, 0x7A2A62), 0, street)
        r = max(5, h * 0.12)
        mx, my = w * 0.7, top + (h - top) * 0.17
        self.light(self.base, mx, my, round(r * 2.4), 0xFF5FA8, 0.5, 1.8)
        for dy in range(-int(r), int(r) + 1):
            half = math.sqrt(max(0, r * r - dy * dy * self.k**2))
            tone = mix(0xFFD0C0, 0xF0509A, int((dy + r) / (2 * r) * 16))
            self.rect(self.base, mx - half, my + dy, 2 * half, 1, tone)
        self.windows, self.signs, self.beacons = [], [], []
        for layer, (tone, wide, low, high, gap) in enumerate(
            (
                (0x2A1547, 9, 0.4, 0.86, 2),
                (0x190E33, 12, 0.25, 0.7, 3),
                (0x0C0A1F, 17, 0.12, 0.5, 3),
            )
        ):
            x, n = -4, 0
            while x < w:
                n += 1
                size = int(wide * (0.7 + 0.8 * chance(n, layer, 1)))
                tall = int((street - top) * (low + (high - low) * chance(n, layer, 2)))
                y = street - tall
                self.rect(self.base, x, y, size, tall, tone)
                edge = mix(tone, 0xE06AC0, 5 - layer)
                self.rect(self.base, x, y, 1, tall, edge)
                self.rect(self.base, x, y, size, 1, edge)
                if chance(n, layer, 3) > 0.55:
                    mast = 3 + int(6 * chance(n, layer, 4))
                    self.rect(self.base, x + size // 2, y - mast, 1, mast, tone)
                    self.beacons.append((x + size // 2, y - mast, chance(n, 5) * 6))
                for b in range(y + 3, street - 2, gap):
                    for a in range(x + 2, x + size - 1, 2 if layer < 2 else 3):
                        if 0 <= a < w:
                            seed = chance(a, b, layer)
                            color = (0xFFD98A, 0x8CE8FF, 0xFFA0D0)[int(seed * 97) % 3]
                            self.windows.append(
                                (b * w + a, color, seed, 26 + 13 * layer)
                            )
                if layer and chance(n, layer, 6) > 0.45 and size > 7:
                    tint = NEON[int(chance(n, layer, 7) * 5.99)]
                    high_sign = 8 + int(8 * chance(n, layer, 8))
                    self.signs.append(
                        (x + size - 4, y + 4, 3, min(high_sign, tall - 8), tint, n)
                    )
                elif layer == 2 and size > 9:
                    self.signs.append((x + 3, y + 3, size - 6, 5, NEON[n % 6], n + 40))
                x += size + int(5 * chance(n, layer, 9)) - layer
        # A window can hide behind a nearer building.
        tones = {0: 0x2A1547, 13: 0x190E33, 26: 0x0C0A1F}
        self.windows = [v for v in self.windows if self.base[v[0]] == tones[v[3] - 26]]
        for y in range(street, h):
            self.base[y * w : y * w + w] = [0x0A0818] * w

    def paint(self, px, t):
        w, h, top = self.w, self.h, self.top
        heat = self.mood.heat
        # More people are awake while the model works.
        awake = 0.36 + 0.3 * heat
        for i, color, seed, part in self.windows:
            turn = int(t / (9 + 20 * seed) + seed * 50)
            if RAND[(int(seed * 4000) * 7 + turn * 131) % 4096] < awake:
                px[i] = mix(px[i], color, part, 64)
        for x, y, wide, tall, color, n in self.signs:
            glow = 0.8 + round(3 * math.sin(t * (0.6 + chance(n, 1)) + n)) / 15
            self.light(
                px,
                x + wide / 2,
                y + tall / 2,
                max(wide, tall) * 0.9,
                color,
                0.28 * glow,
                1.3,
            )
            self.rect(px, x, y, wide, tall, mix(0x100818, color, 5))
            shift = int(t * 1.5) if wide > tall else 0
            for b in range(1, tall - 1):
                for a in range(wide if wide <= tall else wide - 1):
                    if chance((a + shift) // 1, b, n) > 0.42:
                        self.dot(px, x + a, y + b, mix(0x100818, color, int(16 * glow)))
        for x, y, phase in self.beacons:
            self.light(px, x, y, 2, 0xFF3040, 0.5 + 0.5 * math.sin(t * 1.4 + phase))
        for lane in range(4):
            y = top + (self.street - top) * (0.2 + 0.17 * lane)
            way = 1 if lane % 2 else -1
            speed = 5 + 3 * lane
            for n in range(2 + w // 60):
                x = (chance(n, lane, 31) * (w + 20) + way * t * speed) % (w + 20) - 10
                b = y + 2 * math.sin(t * 0.4 + n + lane)
                self.rect(px, x, b, 4 + lane // 2, 1, 0x3A3050)
                self.rect(px, x + 1, b - 1, 2, 1, 0x60E0FF)
                front = x + (4 + lane // 2 if way > 0 else -1)
                back = x + (-1 if way > 0 else 4 + lane // 2)
                self.light(px, front, b, 2.5, 0xFFF2C8, 0.9)
                self.light(px, back, b, 2, 0xFF3050, 0.8)
                for tail in range(1, 5):
                    self.dot(px, back - way * tail, b, 0xFF3050, 26 - 6 * tail)
        self.mirror(px, self.street, h, 0x080614, 22, t, 0.8)
        for x in range(w):
            i = self.street * w + x
            px[i] = mix(px[i], 0xFF7AC8, 14, 64)
        for n in range(int(w * 0.5 * self.amount)):
            speed = 26 + 18 * RAND[n]
            y = (RAND[n + 300] * h + t * speed) % h
            x = (RAND[n + 900] * w - y * 0.18) % w
            for up in range(3):
                self.dot(px, x + up * 0.18, y - up, 0xA8C0FF, 20 - 5 * up)
            if RAND[n] > 0.7 and y > self.street:
                self.dot(px, x, y, 0xD0E0FF, 34)


CAR = (
    "     rrrrrrrrr     ",
    "    rkkkkkkkkkr    ",
    "   rkkkkkkkkkkkr   ",
    " ppppppppppppppppp ",
    "pppppppppppppppppppp",
    "pllllpppkkkpppllllpp",
    "pllllpppkkkpppllllpp",
    "kkkkkkkkkkkkkkkkkkkk",
    " tttt          tttt",
)


class Sunset(Scene):
    seed = 1984

    def build(self):
        w, h, top = self.w, self.h, self.top
        self.horizon = horizon = top + int((h - top) * 0.6)
        self.gradient((0x0A0424, 0x240A4A, 0x6A1470, 0xD03A78, 0xFF8A5C), 0, horizon)
        self.scatter(190, int(horizon * 0.62))
        self.size = r = min(w * 0.17, (horizon - top) * 0.5)
        self.sx, self.sy = w / 2, horizon - r * 0.62
        self.light(self.base, self.sx, self.sy, round(r * 1.9), 0xFF5F9A, 0.6, 1.4)
        self.disk = []
        colors = ramp((0xFFF07A, 0xFFB84A, 0xFF5F6A, 0xE0308C), int(2 * r) + 2)
        for dy in range(-int(r), int(r) + 1):
            y = int(self.sy + dy)
            if 0 <= y < horizon:
                half = math.sqrt(max(0, r * r - dy * dy * self.k**2))
                self.disk.append((y, dy / r, half, colors[int(dy + r)]))
        self.under = self.base[:]
        # Line mountains on both sides.
        self.peaks = []
        for x in range(w):
            away = abs(x - w / 2) / (w / 2)
            tall = max(0, away - 0.2) * 1.25
            peak = tall * (horizon - top) * (0.22 + 0.5 * cloud(x / 13, 5, 17, 3))
            self.peaks.append(peak)
        for x in range(w):
            peak = int(self.peaks[x])
            for up in range(peak):
                y = horizon - 1 - up
                share = up / max(1, peak)
                line = up == peak - 1 or (x + up) % 9 == 0 or (x - up) % 9 == 0
                color = mix(0x120630, 0x3A1060, int(share * 16))
                if line:
                    color = mix(color, 0x40E0FF, 6 + int(8 * share))
                if y >= 0:
                    self.base[y * w + x] = color
        for y in range(horizon, h):
            tone = mix(0x2A0A4A, 0x0A0420, int(16 * (y - horizon) / (h - horizon)))
            self.base[y * w : y * w + w] = [tone] * w

    def paint(self, px, t):
        self.twinkle(px, t)
        w, h = self.w, self.h
        for y, dy, half, color in self.disk:
            # Stripes slide down and grow toward the horizon.
            if dy > -0.15:
                phase = (dy * 5.6 - t * 0.12) % 1
                if phase < 0.24 + 0.36 * (dy + 0.15):
                    continue
            for x in range(int(self.sx - half), int(self.sx + half) + 1):
                if 0 <= x < w and self.horizon - self.peaks[x] > y:
                    px[y * w + x] = color
        heat = self.mood.heat
        grid = mix(0xFF3FC0, 0x5CF0FF, int(16 * heat))
        depth = h - self.horizon
        for n in range(-9, 9):
            foot = w / 2 + (n + 0.5) * w * 0.26
            start = w / 2 + (n + 0.5) * w * 0.055
            for y in range(depth):
                share = y / depth
                x = start + (foot - start) * share
                self.dot(px, x, self.horizon + y, grid, 12 + 40 * share)
        for n in range(16):
            # Rows get closer together near the horizon.
            z = n + 1 - (t * 0.9) % 1
            y = self.horizon + depth * 0.95 / z - depth * 0.95 / 16
            if self.horizon <= y < h:
                part = int(min(60, 14 + 52 / z))
                row = int(y) * w
                px[row : row + w] = [mix(c, grid, part, 64) for c in px[row : row + w]]
        row = self.horizon * w
        px[row : row + w] = [mix(c, 0xFFC0E8, 40, 64) for c in px[row : row + w]]
        if w >= 50 and depth >= 14:
            x, y = w // 2 - 10, h - 13 + round(0.4 * math.sin(t * 5))
            colors = {
                "r": 0xC03A8C,
                "k": 0x120820,
                "p": 0x7A2AA8,
                "l": mix(0xFF3048, 0xFFA0A0, int(6 * heat)),
                "t": 0x05030C,
            }
            self.sprite(px, x, y, CAR, colors)
            for side in (2, 16):
                self.light(px, x + side, y + 6, 5, 0xFF2A50, 0.4 + 0.2 * heat)


SEASONS = {
    # blossom, light blossom, ground, falling
    "spring": (0xE88AB0, 0xFFD2E4, 0x4C8A4A, 0xFFC4DA),
    "summer": (0x2F7A3A, 0x74B84E, 0x3A7A3C, 0x9CCB5A),
    "autumn": (0xB83A24, 0xF08A32, 0x8A6A34, 0xE8662E),
    "winter": (0xC8D6E4, 0xF6FAFF, 0xD4E0EA, 0xFFFFFF),
}
KOI = (" oo  .", "ewooo.", " oo  .")


class Garden(Scene):
    seed = 88
    daylight = True

    def build(self):
        w, h, top = self.w, self.h, self.top
        light, warm = sun(self.hour)
        self.day = light
        span = h - top
        self.water = water = top + int(span * 0.72)
        petals, bright, ground, self.fall = SEASONS[self.season]
        dark = 8 - round(8 * light)

        def lit(color):
            return mix(mix(color, 0x0A1230, dark), 0xFF9A5C, round(warm * 3))

        self.lit = lit
        self.gradient(sky_stops(self.hour), 0, water)
        if light < 0.4:
            self.scatter(190, int(top + span * 0.4))
        mx, my = w * 0.24, top + span * 0.17
        moon = 0xFFF3D0 if light < 0.4 else 0xFFFBE8
        self.light(self.base, mx, my, max(8, h * 0.13), moon, 0.55, 1.7)
        self.ball(self.base, mx, my, max(2.6, h * 0.05), moon)
        # A tall volcano far away and soft hills.
        peak = top + span * 0.2
        for x in range(w):
            away = abs(x - w * 0.42) / (w * 0.27)
            y0 = peak + (water - peak) * min(1, away**0.75 * 0.95 + 0.05)
            if away < 0.05:
                y0 = peak + (water - peak) * 0.13
            snow = peak + span * (0.14 + 0.07 * noise(x / 2.4, 1, 3))
            for y in range(int(y0), water):
                tone = 0xEEF4FA if y < snow else 0x5A7098
                self.base[y * w + x] = mix(lit(tone), self.base[top * w + x], 5)
            hill = water - span * (0.05 + 0.13 * cloud(x / 30, 2, 5))
            for y in range(int(hill), water):
                self.base[y * w + x] = mix(lit(ground), lit(0x35506A), 7)
            near = water - span * (0.02 + 0.06 * cloud(x / 14, 8, 6))
            for y in range(int(near), water):
                self.base[y * w + x] = lit(
                    mix(ground, 0x1E3A24, int(9 * noise(x / 2, y / 2, 7)))
                )
        self._pagoda(int(w * 0.16), water - 2, max(3, int(span * 0.11)))
        self._bridge(w * 0.46, water, w * 0.15, span * 0.1)
        self._tree(w * 0.8, water, span, petals, bright)
        for y in range(water, h):
            tone = lit(mix(0x2E6A7A, 0x123048, int(16 * (y - water) / (h - water))))
            self.base[y * w : y * w + w] = [tone] * w
        # Stones with a lantern on the near shore.
        for n in range(int(w * 0.16)):
            x = w * chance(n, 61)
            size = 1.5 + 2.5 * chance(n, 62)
            y = h - 1 - 2 * chance(n, 63)
            tone = lit(mix(0x5A6068, 0x9AA0A4, int(16 * chance(n, 64))))
            for dx in range(-int(size), int(size) + 1):
                up = math.sqrt(max(0, size**2 - dx * dx)) * 0.7
                for dy in range(int(up) + 3):
                    self.dot(self.base, x + dx, y - up + dy, tone)
        self.lamp = int(w * 0.63), h - 5
        x, y = self.lamp
        stone = lit(0x8A8E92)
        self.rect(self.base, x - 1, y - 3, 3, 6, stone)
        self.rect(self.base, x - 3, y - 4, 7, 1, stone)
        self.rect(self.base, x - 2, y - 7, 5, 3, stone)
        self.rect(self.base, x - 4, y - 8, 9, 1, stone)
        self.rect(self.base, x - 2, y - 9, 5, 1, stone)

    def _pagoda(self, x, y, step):
        lit = self.lit
        self.lamps = []
        for floor in range(4):
            half = int(step * (1.25 - floor * 0.19))
            base = y - floor * step
            self.rect(
                self.base, x - half, base - step + 2, half * 2 + 1, step, lit(0xA8382C)
            )
            for post in range(-half, half + 1, max(2, half // 2)):
                self.rect(self.base, x + post, base - step + 2, 1, step, lit(0x5A1C18))
            self.rect(
                self.base,
                x - 1,
                base - step + 3,
                3,
                step - 1,
                0xFFC66A if self.day < 0.5 else lit(0xE8D8B0),
            )
            if self.day < 0.5:
                self.lamps.append((x, base - step // 2 + 2))
            eave = half + 3
            snow = self.season == "winter"
            for layer in range(3):
                wide = eave - layer * 2
                tone = lit(0xF0F6FC if snow and layer else 0x2C3A44)
                self.rect(
                    self.base, x - wide, base - step + 1 - layer, 2 * wide + 1, 1, tone
                )
            for side in (-1, 1):
                self.dot(self.base, x + side * (eave + 1), base - step, lit(0x2C3A44))
        self.rect(self.base, x, y - 4 * step - 5, 1, 6, lit(0xD8A848))

    def _bridge(self, x, water, half, tall):
        lit = self.lit
        for dx in range(-int(half), int(half) + 1):
            arch = tall * (1 - (dx / half) ** 2)
            y = water - arch
            self.rect(self.base, x + dx, y, 1, 2, lit(0xC83A2C))
            self.rect(self.base, x + dx, y - 5, 1, 1, lit(0xE8583E))
            if dx % 5 == 0:
                self.rect(self.base, x + dx, y - 5, 1, 6, lit(0xA82A22))
            if abs(dx) % 9 == 4:
                self.rect(self.base, x + dx, y, 1, arch, lit(0x7A2018))

    def _tree(self, x, y, span, petals, bright):
        lit = self.lit
        w, h = self.w, self.h
        ends = []

        def grow(a, b, angle, size, wide):
            c, d = a + math.cos(angle) * size, b + math.sin(angle) * size
            for n in range(max(1, int(wide))):
                self.line(self.base, a + n, b, c + n * 0.6, d, lit(0x4A3028))
            if wide < 1.2:
                ends.append((c, d))
                return
            for side in (-1, 1):
                turn = 0.35 + 0.35 * self.rng.random()
                grow(c, d, angle + side * turn, size * 0.74, wide * 0.58)
            ends.append((c, d))

        grow(x, y, -math.pi / 2 - 0.12, span * 0.2, max(2, span * 0.055))
        size = span * 0.115
        for a, b in ends:
            for dy in range(-int(size), int(size) + 1):
                for dx in range(-int(size * 1.5), int(size * 1.5) + 1):
                    d = math.hypot(dx / 1.5, dy) / size
                    p, q = int(a + dx), int(b + dy)
                    grain = noise(p / 1.7, q / 1.5, 19)
                    if d < 0.55 + 0.55 * grain and 0 <= p < w and 0 <= q < min(h, y):
                        if self.season == "winter" and grain < 0.5:
                            continue
                        tone = mix(
                            petals,
                            bright,
                            int(18 * grain - 8 * dy / size) if grain > 0.35 else 0,
                        )
                        self.base[q * w + p] = lit(tone)
        self.crown = x, y - span * 0.45, span * 0.4

    def paint(self, px, t):
        self.twinkle(px, t)
        w, h = self.w, self.h
        night = 1 - self.day
        if night > 0.4:
            for x, y in self.lamps:
                self.light(px, x, y, 7, 0xFFB050, 0.42 * night, 1.6)
        self.mirror(px, self.water, h, self.lit(0x1E5468), 24, t, 0.9)
        # The mirror also covers the stones. Bring the near shore back.
        for i in range(max(self.water + 1, h - 14) * w, h * w):
            y = i // w
            if (
                self.base[i] != self.base[y * w]
                and self.base[i] != self.base[y * w + w - 1]
            ):
                px[i] = self.base[i]
        for n in range(3 + w // 40):
            tone = (0xF0582C, 0xF6F0E4, 0xF2A93A)[n % 3]
            a = t * (0.05 + 0.05 * chance(n, 71)) + n * 2.1
            x = w * ((n + 0.5) / (3 + w // 40) + 0.16 * math.sin(a))
            y = self.water + (h - self.water) * (
                0.28 + 0.4 * chance(n, 73) + 0.08 * math.cos(a * 1.7)
            )
            colors = {
                "o": self.lit(tone),
                "w": self.lit(0xF6F0E4),
                ".": self.lit(mix(tone, 0xFFFFFF, 6)),
                "e": self.lit(0xD8A890),
            }
            self.sprite(px, x, y, KOI, colors, math.cos(a) > 0)
        for n in range(3):
            age = (t * 0.16 + n / 3) % 1
            seed = int(t * 0.16 + n / 3)
            x, y = (
                w * chance(n, seed, 81),
                self.water + (h - self.water) * (0.15 + 0.5 * chance(n, seed, 82)),
            )
            for m in range(28):
                a = m / 28 * TAU
                self.dot(
                    px,
                    x + math.cos(a) * 9 * age,
                    y + math.sin(a) * 3 * age,
                    0xD8F0F4,
                    24 * (1 - age),
                )
        if night > 0.3:
            x, y = self.lamp
            glow = night * (0.75 + 0.08 * math.sin(t * 3))
            self.rect(px, x - 1, y - 6, 3, 2, 0xFFD27A)
            self.light(px, x, y - 5, 9, 0xFFA848, glow, 1.7)
        cx, cy, reach = self.crown
        winter = self.season == "winter"
        count = 70 if winter else {"spring": 60, "autumn": 38}.get(self.season, 10)
        gust = 1 + 0.9 * self.mood.heat
        for n in range(int(count * self.amount)):
            age = (t * (0.035 + 0.035 * RAND[n]) + RAND[n + 200]) % 1
            if winter:
                x = (RAND[n + 400] * w + 6 * math.sin(age * 7 + n)) % w
                y = self.top + age * (h - self.top)
            else:
                x = (
                    cx
                    + (RAND[n + 400] - 0.45) * reach * 2
                    - age * w * 0.55 * RAND[n + 600] * gust
                )
                x += 3 * math.sin(age * 12 + n)
                y = cy + (RAND[n + 800] - 0.5) * reach * 0.6 + age * (h - cy)
            self.dot(px, x, y, self.lit(self.fall), 58)


class Train(Scene):
    """A window seat. The land outside is made from the distance travelled."""

    seed = 903
    LANDS = ("fields", "town", "forest", "sea", "city", "tunnel", "hills")
    LENGTH = 260

    def build(self):
        w, h = self.w, self.h
        self.gradient((0x070B1E, 0x101A3A, 0x24305C, 0x3C4070), 0, h)
        self.scatter(170, int(h * 0.5))
        side = max(3, w // 22)
        self.left, self.right = side, w - side
        self.high = self.top + 3
        self.low = h - max(6, h // 7)
        self.horizon = self.high + int((self.low - self.high) * 0.62)
        self.frame = []
        middle = w // 2
        wall, wood = 0x2C2026, 0x6A4630
        for y in range(h):
            for x in range(w):
                edge = min(
                    x - self.left, self.right - 1 - x, y - self.high, self.low - 1 - y
                )
                bar = abs(x - middle) < 2
                if edge >= 0 and not bar:
                    # Rounded corners.
                    a = min(x - self.left, self.right - 1 - x)
                    b = min(y - self.high, self.low - 1 - y)
                    if a + b >= 3:
                        continue
                color = mix(wall, 0x140E14, int(12 * abs(y / h - 0.5)))
                if y >= self.low + 1:
                    color = mix(
                        wood, 0x3A2418, int(16 * (y - self.low) / (h - self.low))
                    )
                    if noise(x / 9, y / 1.3, 4) > 0.66:
                        color = mix(color, 0x2A1810, 6)
                elif -2 <= edge < 0 or bar:
                    color = 0x9A7A4C if edge == -1 or x == middle - 1 else 0x5A4630
                self.frame.append((y * w + x, color))
        warm = []
        lamp = self.left // 2, self.high + (self.low - self.high) * 0.3
        self.lamp = lamp
        for i, color in self.frame:
            d = math.hypot(i % w - lamp[0], i // w - lamp[1]) / (w * 0.3)
            warm.append((i, mix(color, 0xFFB868, int(7 * max(0, 1 - d)))))
        self.frame = warm
        self.moon = (
            self.left + (self.right - self.left) * 0.78,
            self.high + (self.horizon - self.high) * 0.28,
        )

    def _land(self, place):
        n = math.floor(place / self.LENGTH)
        if chance(n, 5) < 0.14:
            return "tunnel"
        return self.LANDS[int(chance(n, 3) * 4.99)]

    def paint(self, px, t):
        self.twinkle(px, t)
        w = self.w
        left, right, horizon, low = self.left, self.right, self.horizon, self.low
        self.light(px, *self.moon, 13, 0xBFD0FF, 0.4, 1.6)
        self.ball(px, *self.moon, 3.7, 0xFFF8E0)
        way = t * 14
        dark = 0.0
        lands = {}
        for x in range(left, right):
            far = way * 0.12 + x
            hill = (
                horizon - 2 - (horizon - self.high) * 0.42 * cloud(far / 42, 1, 11, 3)
            )
            for y in range(int(hill), horizon):
                px[y * w + x] = 0x1B2648
            place = way * 0.45 + x
            key = math.floor(place / self.LENGTH)
            if key not in lands:
                lands[key] = self._land(place)
            land = lands[key]
            col = math.floor(place)
            if land == "sea":
                for y in range(horizon - 1, low):
                    glint = noise(col / 3 + t * 0.4, y * 1.4, 12)
                    near = 1 - abs(x - self.moon[0]) / 16
                    tone = mix(0x14264C, 0x2C4A7C, int(9 * glint))
                    if near > 0 and glint > 0.55:
                        tone = mix(tone, 0xE8ECFF, int(13 * near))
                    px[y * w + x] = tone
                continue
            tall = 1
            if land in ("city", "town"):
                block = col // (9 if land == "city" else 8)
                part = col % (9 if land == "city" else 8)
                if chance(block, 21) > (0.12 if land == "city" else 0.45) and part < 7:
                    tall = (
                        8 + 15 * chance(block, 22)
                        if land == "city"
                        else 4 + 3 * chance(block, 22) + 2 - abs(part - 3)
                    )
                tone = 0x0E1630
            elif land == "forest":
                tall = 3 + 9 * chance(col // 5, 23) * (1 - abs(col % 5 - 2) / 3)
                tone = 0x0A1A22
            else:
                tall = 1 + 3 * cloud(place / 22, 2, 13, 2)
                tone = 0x14223A
            for y in range(int(horizon - tall), horizon):
                if y >= self.high:
                    px[y * w + x] = tone
            if land in ("city", "town") and tall > 3:
                for y in range(
                    int(horizon - tall) + (2 if land == "city" else 4), horizon - 1, 2
                ):
                    if part in (1, 3, 5) and chance(col, y, 24) > 0.52:
                        px[y * w + x] = (0xFFD080, 0xFFE8B8, 0x9FD8FF)[
                            int(chance(col, y, 25) * 2.4)
                        ]
            for y in range(horizon, low):
                px[y * w + x] = (
                    0x26344A
                    if chance((way * (0.45 + (y - horizon) / 30) + x) // 4, y, 14)
                    > 0.93
                    else mix(
                        0x18243C, 0x0C1222, (y - horizon) * 5 // (low - horizon) * 4
                    )
                )
            near = way * 1.6 + x
            bush = 7 * cloud(near / 11, 3, 15, 3) - 1.5
            for y in range(int(low - max(0, bush)), low):
                px[y * w + x] = 0x070C16
        # Lamps and poles close to the track.
        gap = 74
        first = math.floor(way * 2.4 / gap)
        for n in range(first, first + (right - left) // gap + 2):
            x = left + n * gap - way * 2.4
            self.rect(px, x, self.high + 6, 2, low - self.high - 6, 0x05070E)
            self.rect(px, x - 5, self.high + 9, 12, 1, 0x05070E)
        middle = way * 0.45 + (left + right) / 2
        if self._land(middle) == "tunnel":
            inside = middle % self.LENGTH
            dark = min(1, inside / 26, (self.LENGTH - inside) / 26)
            part = int(62 * dark)
            for y in range(self.high, low):
                a = y * w + left
                b = y * w + right
                px[a:b] = [mix(c, 0x06060A, part, 64) for c in px[a:b]]
            for n in range(-1, 4):
                x = left + (n * 90 - way * 1.6) % 360 - 40
                y = self.high + (low - self.high) * 0.3
                self.light(px, x, y, 11, 0xFFB45A, 0.6 * dark, 1.8)
                self.rect(
                    px,
                    x + 40,
                    self.high,
                    2,
                    low - self.high,
                    mix(0x06060A, 0x1C1A20, int(16 * dark)),
                )
                self.rect(px, x - 3, y, 7, 1, mix(0x201810, 0xFFE0A0, int(16 * dark)))
        # Rain comes and goes.
        rain = max(0.0, noise(way / 900, 4, 16) - 0.45) * 2.4 * (1 - dark)
        for n in range(int(80 * rain * self.amount)):
            slip = 0.5 + 2.4 * RAND[n]
            y = self.high + (RAND[n + 100] * 80 + t * slip) % (low - self.high)
            x = left + (RAND[n + 500] * (right - left) - t * (0.8 + slip) * 1.5) % (
                right - left
            )
            self.dot(px, x, y, 0xC8D8F4, 34)
            self.dot(px, x + 1, y - 0.6, 0xC8D8F4, 18)
        for i, color in self.frame:
            px[i] = color
        x, y = self.lamp
        self.light(px, x, y, 8, 0xFFC878, 0.55 + 0.2 * self.mood.heat, 1.5)
        self.rect(px, x - 1, y - 2, 3, 3, 0xFFE8B8)
        # A cup of tea on the table.
        x, y = int(w * 0.72), self.low + 2
        self.rect(px, x, y, 7, 4, 0xE8E4DC)
        self.rect(px, x + 7, y + 1, 1, 2, 0xE8E4DC)
        self.rect(px, x, y, 7, 1, 0x8A5030)
        for n in range(9):
            age = (t * 0.13 + n / 9) % 1
            self.dot(
                px,
                x + 3 + 2.4 * math.sin(age * 6 + n),
                y - 1 - age * 11,
                0xF0F0F0,
                20 * (1 - age),
            )
