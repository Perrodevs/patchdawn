"""Northern lights, the deep ocean and a summer forest at night."""

import math

from continuum_code.worlds.engine.cell_color import mix
from continuum_code.worlds.gallery.canvas import (
    RAND,
    Scene,
    chance,
    cloud,
    noise,
    ramp,
    sun,
)

TAU = 2 * math.pi


class Aurora(Scene):
    seed = 66

    def build(self):
        w, h = self.w, self.h
        self.shore = shore = self.top + int((h - self.top) * 0.7)
        self.gradient((0x030612, 0x061226, 0x0A2236, 0x123444), 0, shore)
        self.scatter(230, shore - 6)
        self.ridge = []
        for x in range(w):
            far = 3 + 13 * cloud(x / 24, 3, 5)
            near = 1 + 3.5 * cloud(x / 15, 9, 8, 3)
            self.ridge.append((far, near))
            for y in range(int(shore - far), shore):
                if 0 <= y < h:
                    up = shore - y
                    snow = up > far * 0.55 + 4 * noise(x / 2.2, y / 3, 6)
                    color = 0x35506A if snow else 0x13202F
                    if snow and noise(x / 2.1, y / 1.7, 7) > 0.6:
                        color = 0x55738C
                    self.base[y * w + x] = color
            for y in range(int(shore - near), shore):
                if 0 <= y < h:
                    self.base[y * w + x] = 0x08121C
        # Pines along the shore.
        x = 0
        while x < w:
            tall = 3 + int(6 * self.rng.random())
            if chance(x // 13, 4) > 0.35:
                for up in range(tall):
                    half = (tall - up) * 0.32 * (0.6 + 0.4 * (up % 2))
                    for dx in range(-int(half), int(half) + 1):
                        self.dot(self.base, x + dx, shore - 1 - up, 0x040A10)
            x += 2 + self.rng.randrange(6)
        # A small tent with a light inside.
        self.camp = int(w * 0.18)
        for up in range(5):
            for dx in range(up - 4, 5 - up):
                tone = 0xFFB65C if abs(dx) < 3 - up else 0xC46A34
                self.dot(self.base, self.camp + dx, shore - 1 - up, tone)
        for y in range(shore, h):
            self.base[y * w : y * w + w] = [0x061420] * w
        self.glow = ramp(
            (0x9CFFD0, 0x3CF08C, 0x1FC98A, 0x2E8FB0, 0x7B4FD0, 0xB04AA8), 48
        )

    def paint(self, px, t):
        self.twinkle(px, t)
        w = self.w
        span = self.shore - self.top
        heat = self.mood.heat
        for n in range(3):
            speed = (0.05, -0.07, 0.04)[n]
            foot = self.top + span * (0.62, 0.5, 0.4)[n]
            strength = (1.0, 0.7, 0.5)[n] * (0.8 + 0.5 * heat)
            for x in range(0, w, 2):
                a = x / w * (4.2 + n) + n * 2 + t * speed
                fold = math.sin(a) + 0.5 * math.sin(a * 2.3 - t * 0.09)
                base = foot + fold * span * 0.1
                base = min(base, self.shore - self.ridge[x][0])
                body = noise(x / 31 + t * speed * 2, n * 3 + t * 0.03, 11)
                ray = noise(x / 3.2 - t * 0.5 * (1 - n % 2 * 2), n + t * 0.1, 12)
                power = strength * max(0, body * 1.9 - 0.45) * (0.45 + 0.7 * ray)
                if power < 0.05:
                    continue
                tall = int(span * (0.36 + 0.4 * ray * body + 0.08 * heat))
                bottom = int(base)
                step = 47 / max(1, tall)
                for up in range(-2, tall):
                    y = bottom - up
                    if not self.top <= y < self.shore:
                        continue
                    fade = (1 - up / tall) ** 1.3 if up >= 0 else 0.4 + 0.2 * up
                    part = int(min(52, 58 * power * fade)) & 62
                    if part <= 0:
                        continue
                    color = self.glow[int(max(0, up) * step)]
                    i = y * w + x
                    px[i] = mix(px[i], color, part, 64)
                    if x + 1 < w:
                        px[i + 1] = mix(px[i + 1], color, part, 64)
        flame = 0.55 + 0.12 * math.sin(t * 2.1) + 0.08 * math.sin(t * 5.3)
        self.light(px, self.camp, self.shore - 2, 6, 0xFF9A40, flame)
        self.mirror(px, self.shore, self.h, 0x04121E, 16, t, 1.0)
        for n in range(int(w * 0.25)):
            # Broken light on the lake.
            y = self.shore + int((self.h - self.shore) * chance(n, 5))
            x = (chance(n, 6) * w + t * (0.4 + chance(n, 7))) % w
            self.dot(px, x, y, 0x8CD8C8, 9 + 9 * math.sin(t * 0.8 + n))


FISH = ("  ..  .", ".oooo..", "eoooooo", ".oooo..", "  ..  .")
SMALL = (" oo x", "eooox", " oo x")


class Ocean(Scene):
    seed = 20
    daylight = True

    def build(self):
        w, h = self.w, self.h
        day, _ = sun(self.hour)
        self.day = day
        part = round(day * 64)
        self.gradient(
            [
                mix(a, b, part, 64)
                for a, b in zip(
                    (0x0A2A4C, 0x071B3A, 0x050F28, 0x030818),
                    (0x2FA6C8, 0x12699C, 0x0A3A6C, 0x061E42),
                )
            ]
        )
        self.floor = []
        for x in range(w):
            up = 5 + 9 * cloud(x / 24, 4, 3)
            self.floor.append(h - int(up))
            for y in range(h - int(up), h):
                if y >= 0:
                    tone = noise(x / 2.5, y / 2, 7)
                    color = mix(0x0B1626, 0x2B3A48, int(tone * (8 + 6 * day)))
                    self.base[y * w + x] = color
        self.weeds = []
        x = 3
        while x < w:
            if chance(x, 9) > 0.35:
                kind = self.rng.random()
                self.weeds.append(
                    (x, self.floor[x], 6 + int(16 * self.rng.random()), kind)
                )
            x += 2 + self.rng.randrange(7)
        for _ in range(int(w / 13)):
            # Corals.
            x = self.rng.randrange(w)
            color = self.rng.choice((0xB0446C, 0xC76A3A, 0x7A4AA8, 0x3A8C8C))
            for branch in range(5):
                a = -math.pi / 2 + (branch - 2) * 0.42
                size = 3 + 3 * self.rng.random()
                y = self.floor[x]
                self.line(
                    self.base,
                    x,
                    y,
                    x + math.cos(a) * size,
                    y + math.sin(a) * size,
                    mix(color, 0x081428, 5),
                )

    def paint(self, px, t):
        w, h, top = self.w, self.h, self.top
        span = h - top
        heat = self.mood.heat
        # Rays from the surface follow the real hour.
        for n in range(7):
            sway = math.sin(t * 0.13 + n * 1.7)
            x = w * (n + 0.5) / 7 + sway * 7
            power = (3 + 15 * self.day) * (0.6 + 0.4 * math.sin(t * 0.3 + n * 2.1))
            wide = 2 + 3 * chance(n, 2)
            for y in range(int(h * 0.75)):
                part = int(power * (1 - y / (h * 0.75)))
                if part < 1:
                    break
                left = int(x + y * 0.42 - wide)
                for a in range(max(0, left), min(w, int(left + 2 * wide + y * 0.05))):
                    i = y * w + a
                    px[i] = mix(px[i], 0xBFEFF2, part, 64)
        for x, y, tall, kind in self.weeds:
            color = 0x1F6A4A if kind < 0.6 else 0x5A3A78
            for up in range(tall):
                bend = math.sin(t * 0.7 + x * 0.3 + up * 0.28) * up * 0.13
                self.dot(px, x + bend, y - up, mix(color, 0x9FE0A0, up * 5 // tall))
        self._whale(px, t, span)
        colors = (
            {".": 0xD98A3A, "o": 0xF2B45A, "e": 0x101820},
            {".": 0x3F7FC0, "o": 0x79B8EA, "e": 0x101820},
            {".": 0xB04A6A, "o": 0xE07C92, "e": 0x101820},
        )
        for n in range(3 + w // 45):
            speed = 1.8 + 3.0 * chance(n, 21)
            left = n % 2 == 0
            lap = (chance(n, 22) * (w + 30) + t * speed) % (w + 30) - 15
            x = w - lap if left else lap
            y = top + span * (0.18 + 0.6 * chance(n, 23)) + 2 * math.sin(t * 0.5 + n)
            tint = {
                k: mix(v, 0x0A2A50, 9 - int(4 * self.day))
                for k, v in colors[n % 3].items()
            }
            self.sprite(px, x, y, FISH, tint, not left)
        for school in range(1 + w // 110):
            cx = (t * 3.1 + school * 97) % (w + 60) - 30
            cy = top + span * (0.32 + 0.3 * chance(school, 31))
            for n in range(int(26 * min(2, 0.3 + self.amount))):
                a = RAND[n + school * 50] * TAU
                r = 13 * math.sqrt(RAND[n + 300])
                x = cx + math.cos(a) * r + 1.5 * math.sin(t * 0.9 + n)
                y = cy + math.sin(a) * r * 0.42 + math.sin(t * 0.7 + n * 1.3)
                self.dot(px, x, y, 0xA8D8E8, 40)
                self.dot(px, x - 1, y, 0x5A90B0, 34)
        for n in range(3 + w // 50):
            self._jelly(px, t, n, span, heat)
        for n in range(int(60 * self.amount)):
            x = (RAND[n] * w + 3 * math.sin(t * 0.2 + n)) % w
            y = (RAND[n + 500] * h + t * (0.5 + RAND[n + 900])) % h
            self.dot(px, x, y, 0xBFE4F0, 8 + 12 * RAND[n + 40])
        for vent in range(3):
            x0 = w * chance(vent, 61)
            for n in range(9):
                age = (t * 0.09 + n / 9 + vent * 0.4) % 1
                x = x0 + 2.4 * math.sin(age * 17 + n)
                self.dot(px, x, h - 8 - age * span, 0xD8F6FF, 44 * (1 - age * 0.6))

    def _whale(self, px, t, span):
        lap = (t + 30) % 95
        if lap > 62:
            return
        size = max(34, min(84, self.w * 0.38))
        x0 = self.w + 6 - lap / 62 * (self.w + size + 24)
        y0 = self.top + span * 0.36 + 3 * math.sin(t * 0.21)
        body = mix(0x16304C, 0x3A6A8C, round(12 * self.day))
        belly = mix(body, 0xB8D4DC, 5 + int(3 * self.day))
        for n in range(int(size)):
            s = n / size
            half = size * 0.105 * math.sin(math.pi * min(1, s**0.62)) ** 0.7
            if s > 0.86:
                half = size * 0.012
            wave = math.sin(t * 1.1 - s * 3.2) * size * 0.05 * s * s
            for dy in range(-int(half), int(half * 0.95) + 1):
                low = dy > half * 0.3 and s < 0.62
                line = low and int(dy) % 2 == 0
                self.dot(
                    px,
                    x0 + n,
                    y0 + dy + wave,
                    mix(belly, body, 5) if line else belly if low else body,
                    58,
                )
            if s > 0.86:
                fluke = (s - 0.86) * size * 0.75
                for side in (-1, 1):
                    self.line(
                        px,
                        x0 + n,
                        y0 + wave,
                        x0 + n,
                        y0 + wave + side * fluke * 0.7,
                        body,
                        58,
                    )
        eye = int(size * 0.14)
        self.dot(px, x0 + eye, y0 + size * 0.02, 0xE8F4F8)
        flap = math.sin(t * 0.9) * 0.25
        for n in range(int(size * 0.17)):
            for m in range(3):
                self.dot(
                    px,
                    x0 + size * 0.27 + n * 0.8 + m,
                    y0 + size * 0.07 + n * (0.62 + flap),
                    mix(body, 0x081428, 4),
                )

    def _jelly(self, px, t, n, span, heat):
        size = 3.4 + 4 * chance(n, 41)
        beat = math.sin(t * (0.9 + 0.3 * chance(n, 42)) + n * 2)
        x = self.w * chance(n, 43) + 9 * math.sin(t * 0.07 + n)
        lap = (chance(n, 44) + t * 0.004 * (1 + chance(n, 45))) % 1
        y = self.top + span * (0.95 - 1.0 * lap) - beat
        color = (0xFF8AD8, 0x8AB8FF, 0x7CF0E0, 0xC79BFF)[n % 4]
        self.light(px, x, y, round(size * 2.3), color, 0.3 + 0.25 * heat + 0.06 * beat)
        wide = size * (1 + 0.14 * beat)
        for dy in range(-int(size), 1):
            half = wide * math.sqrt(max(0, 1 - (dy / size) ** 2))
            for dx in range(-int(half), int(half) + 1):
                rim = abs(dx) > half - 1.2 or dy == -int(size)
                self.dot(px, x + dx, y + dy, color, 52 if rim else 24)
        for arm in range(-2, 3):
            reach = size * (1.7 + 0.5 * chance(arm + 5, n))
            for d in range(int(reach)):
                sway = math.sin(t * 1.1 + d * 0.55 + arm + n) * (0.4 + d * 0.13)
                self.dot(
                    px,
                    x + arm * wide / 2.7 + sway,
                    y + 1 + d,
                    color,
                    40 * (1 - d / reach),
                )


class Fireflies(Scene):
    seed = 7

    def build(self):
        w, h, top = self.w, self.h, self.top
        self.gradient((0x050A1C, 0x0A1A30, 0x14303C, 0x1A3A38))
        self.scatter(150, int(h * 0.5))
        self.light(self.base, w * 0.78, top + (h - top) * 0.2, 26, 0x9FB8D8, 0.6, 1.6)
        r = max(3.5, h * 0.05)
        self.ball(self.base, w * 0.78, top + (h - top) * 0.2, r, 0xFFF6DC)
        self.ground = []
        # Far trees fade into the mist. Near ones are almost black.
        for layer, (tone, count, thick, foot) in enumerate(
            (
                (0x1B3A40, 0.13, 1.2, 0.8),
                (0x102A2E, 0.07, 2.2, 0.87),
                (0x07161A, 0.03, 4.0, 0.95),
            )
        ):
            line = top + (h - top) * foot
            for x in range(w):
                y0 = int(line - 4 * cloud(x / 17, layer, 30 + layer, 3))
                if layer == 2:
                    self.ground.append(y0)
                for y in range(max(0, y0), h):
                    self.base[y * w + x] = tone
            for n in range(int(w * count) + 1):
                x = w * chance(n, layer, 51)
                lean = (chance(n, layer, 52) - 0.5) * 0.12
                wide = thick * (0.7 + 0.6 * chance(n, layer, 53))
                if abs(x - w * 0.78) < h * 0.09 + wide:
                    # Leave a clearing around the moon.
                    continue
                for y in range(int(line) + 2):
                    grow = 1 + 0.9 * max(0, 1 - (line - y) / 7) ** 2
                    mid = x + (line - y) * lean + 1.2 * (noise(y / 11, n, 9) - 0.5)
                    for a in range(
                        int(mid - wide * grow / 2), int(mid + wide * grow / 2) + 1
                    ):
                        self.dot(self.base, a, y, tone)
                for branch in range(2 + layer):
                    y = line * (0.25 + 0.4 * chance(n, layer, branch, 54))
                    side = 1 if chance(n, branch, 55) > 0.5 else -1
                    reach = 5 + 8 * chance(n, branch, 56) + 3 * layer
                    mid = x + (line - y) * lean
                    self.line(
                        self.base, mid, y, mid + side * reach, y - reach * 0.6, tone
                    )
            depth = top + (h - top) * (0.14 + 0.05 * layer)
            for x in range(w):
                low = int(depth * (0.45 + 1.0 * cloud(x / 13, layer * 4, 70 + layer)))
                for y in range(min(h, low)):
                    if math.hypot(x - w * 0.78, y - top - (h - top) * 0.2) < h * 0.1:
                        continue
                    if noise(x / 2.3, y / 2.0, 73 + layer) > 0.24 + 0.5 * y / low:
                        self.base[y * w + x] = tone
        for x in range(w):
            for blade in range(int(5 * chance(x, 81))):
                self.dot(self.base, x, self.ground[x] - blade, 0x07161A)

    def paint(self, px, t):
        self.twinkle(px, t)
        w, h, top = self.w, self.h, self.top
        span = h - top
        for band in range(3):
            y0 = top + span * (0.62 + 0.11 * band)
            for x in range(0, w, 2):
                v = noise(x / 23 + t * (0.05 + 0.03 * band), band * 7, 90)
                part = int(26 * (v - 0.35))
                if part <= 0:
                    continue
                y = int(y0 + 3 * math.sin(x / 19 + band))
                for dy, share in ((-2, 1), (-1, 2), (0, 3), (1, 3), (2, 2), (3, 1)):
                    if 0 <= y + dy < h:
                        i = (y + dy) * w + x
                        px[i] = mix(px[i], 0x7FA8A0, part * share // 3, 64)
                        if x + 1 < w:
                            px[i + 1] = mix(px[i + 1], 0x7FA8A0, part * share // 3, 64)
        heat = self.mood.heat
        together = 0.14 + 0.86 * max(0, math.sin(t * 0.8)) ** 2
        for n in range(
            int(min(40 + w * 0.5, w * span / 60) * min(2.2, 0.25 + 0.75 * self.amount))
        ):
            a, b, c = RAND[n], RAND[n + 600], RAND[n + 1200]
            x = (
                a * w
                + 7 * math.sin(t * (0.13 + 0.1 * b) + n)
                + 3 * math.sin(t * 0.37 + n * 2)
            ) % w
            y = (
                top
                + span * (0.32 + 0.62 * b)
                + 4 * math.sin(t * (0.17 + 0.1 * c) + n * 3)
            )
            alone = max(0, math.sin(t * (0.45 + 0.5 * c) + n * 1.7)) ** 3
            # They light up in step while the model works.
            glow = alone + (together - alone) * heat
            if glow > 0.08:
                self.light(
                    px,
                    x,
                    y,
                    2.5 if c < 0.75 else 4,
                    0xC8F060,
                    glow * (0.8 + 0.2 * heat),
                    1.8,
                )
                self.dot(px, x, y, 0xF6FFC0, 64 * min(1, glow * 1.4))
