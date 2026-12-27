"""Parametric worlds. A fixed seed keeps geometry stable across repaints."""

from math import cos, exp, pi, sin, sqrt, tau

from continuum_code.worlds.engine.cell_color import GLYPH, mix
from continuum_code.worlds.gallery.canvas import Scene, chance, noise

ICE, GOLD, FIRE, PINK = 0x84EDFF, 0xFFCA74, 0xFF532C, 0xFF8DD2
BONE, DARK, MINT = 0xFFF4D4, 0x070B1D, 0x66F4C1


class Horizon(Scene):
    contiguous = True

    def build(self):
        self.cx, self.cy = self.w * 0.57, (self.top + self.h) * 0.5
        self.r = max(1, min(self.w * 0.29, (self.h - self.top) * 0.31))
        self.gradient((0x040615, 0x201941, 0x08162B))
        self.scatter(310)
        self.light(self.base, self.cx, self.cy, round(self.r * 1.65), 0x4653AC, 0.3)

    def dust(self, px, t):
        self.twinkle(px, t)
        count = int(self.w * self.h * 0.013 * self.amount * self.detail)
        if self.raster:
            self.raster.dust(max(0, count), t, ICE)
            return
        for i in range(count):
            z = 1 + i % 3
            x = (chance(i, 4) * self.w + t * z * 0.6) % self.w
            y = chance(i, 9) * self.h
            self.dot(px, x, y, ICE, 5 + z * 4)

    def spark(self, x, y, color):
        """Resolve a point in a 2×4 subcell; ASCII terminals use a plain star."""
        xx, yy = int(x * 2), int(y * 2)
        if 0 <= xx < self.w * 2 and 0 <= yy < self.h * 2:
            i = yy // 4 * self.w + xx // 2
            glyph = GLYPH["*"]
            if not self.coarse:
                bit = (1, 2, 4, 64, 8, 16, 32, 128)[4 * (xx % 2) + yy % 4]
                glyph = 1 << 56 | bit | (self.marks.get(i, (0,))[0] & 255)
            self.marks[i] = glyph, color

    def sphere(self, px, x, y, radius, color, angle):
        n = max(1, round(radius))
        if self.raster:
            self.raster.sphere(x, y, n, DARK, color, angle)
            return
        ca, sa = cos(angle), sin(angle)
        for v in range(-n, n + 1):
            for u in range(-n, n + 1):
                z = n * n - u * u - v * v
                if z >= 0:
                    light = (u * ca - v * 0.45 + sqrt(z) * sa) / n
                    self.dot(
                        px, x + u, y + v, mix(DARK, color, int(9 + 52 * light), 64)
                    )

    def orbit(self, px, t, radius, tilt, roll, color):
        c, s = cos(roll), sin(roll)
        count = max(12, int(7 * radius * self.detail))
        ct, st = cos(tilt), sin(tilt)
        if self.raster:
            self.raster.orbit(self.cx, self.cy, radius, count, t, tilt, roll, color)
        for i in range(0, count, 11 if self.raster else 1):
            a = tau * i / count + t
            sa = sin(a)
            depth = sa * st
            r = radius / (1.1 - depth * 0.27)
            u, v = r * cos(a), r * sa * ct
            x, y = self.cx + u * c - v * s, self.cy + u * s + v * c
            if i % 11 == 0:
                self.spark(x, y, color)
            else:
                self.dot(px, x, y, color, 31 + 22 * depth)


class Supernova(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        age = (t / 13 + 0.36) % 1
        blast = max(0, age - 0.25)
        x, y, r = self.cx, self.cy, self.r
        self.light(px, x, y, round(2 * r), PINK, 0.28 + 0.62 * exp(-blast * 6))
        count = max(0, int(680 * self.detail * self.amount))
        expansion = blast**0.6
        part = int(56 * (1 - age))
        if self.raster:
            self.raster.nova(x, y, r, count, expansion, part, ICE, FIRE)
        for i in range(0, count, 9 if self.raster else 1):
            a = i * 2.39996
            d = r * (1 + 0.17 * sin(a * 7)) * (expansion * (1 + chance(i) * 1.9) + 0.08)
            u, v = x + cos(a) * d, y + sin(a) * d * 0.81
            if not self.raster:
                self.dot(px, u, v, ICE if i % 3 else FIRE, part)
            if i % 9 == 0:
                self.spark(u, v, mix(GOLD, 0x33235C, round(age * 16)))
        self.ball(px, x, y, r * (0.34 - age if not blast else 0.07), BONE)
        self.line(px, x - r, y, x + r, y, BONE, 17)


class Binary(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        phase = (t / 35 + 0.14) % 1
        sep = self.r * min(1, (1 - phase) * 2, phase * 12)
        a = t * 0.45 + phase**5 * 16
        for side, color in ((-1, GOLD), (1, ICE)):
            x = self.cx + side * sep * cos(a)
            y = self.cy + side * sep * sin(a) * 0.55
            r = self.r * 0.41
            self.light(px, x, y, round(2.7 * r), color, 0.61)
            self.ball(px, x, y, r + 1, color)
            self.ball(px, x, y, r, 0x010108)
            count = int(245 * self.detail)
            if self.raster:
                self.raster.ring(x, y, r, max(0, count), t * side, color)
                continue
            for i in range(count):
                angle = i * 2.4 + t * side
                d = r * (1.1 + chance(i, 3))
                self.dot(
                    px,
                    x + d * cos(angle),
                    y + d * (0.23 * sin(angle) + 0.17 * cos(angle)),
                    color,
                    30 + 30 * sin(angle),
                )


class Storm(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        x, y, r = self.cx, self.cy, self.r
        self.light(px, x, y, round(2 * r), FIRE, 0.92)
        if self.raster:
            self.raster.storm(x, y, r, t, FIRE, 0xA82413, 0xFFF2A8)
            return
        for j in range(32):
            a = j * 2.4 + t * 0.04
            strength = 0.6 + 0.4 * sin(j + t)
            for i in range(30):
                b = i / 30 * pi
                d = r * (1 + 0.55 * sin(b) * strength)
                self.dot(
                    px, x + d * cos(a + b * 0.13), y + d * sin(a + b * 0.13), FIRE, 37
                )
        n = round(r)
        for v in range(-n, n + 1):
            for u in range(-n, n + 1):
                if u * u + v * v <= n * n:
                    k = noise(u * 0.26 + t * 0.4, v * 0.35)
                    self.dot(
                        px,
                        x + u,
                        y + v,
                        mix(
                            0xA82413,
                            0xFFF2A8,
                            int(6 + 50 * k + 8 * sin(t + u * 0.21)),
                            64,
                        ),
                    )


class Tunnel(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        for i in range(23):
            z = (i / 23 - t * 0.105) % 1
            r = self.r * 0.25 / (0.05 + z)
            x = self.cx + self.r * z * sin(t * 0.47 + z * 3)
            y = self.cy + self.r * z * 0.44 * cos(t * 0.63 + z * 3)
            if self.raster:
                self.raster.tunnel(x, y, r, z, t, 0x704EE8)
            for j in range(0, 64, 4 if self.raster else 1):
                a = tau * j / 64 + z * 2.1 + t * 0.24
                u, v = x + r * cos(a), y + r * sin(a) * 0.75
                if j % 4:
                    self.dot(px, u, v, 0x704EE8, 43)
                else:
                    self.spark(u, v, mix(ICE, PINK, i % 16))


class Eclipse(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        x, y, r = self.cx, self.cy, self.r
        self.light(px, x, y, round(r * 1.9), GOLD, 0.85)
        for i in range(110):
            a = i * tau / 110
            d = r * (1.1 + chance(i) * 0.35 + 0.12 * sin(a * 9 + t))
            self.line(px, x, y, x + d * cos(a), y + d * sin(a), BONE, 14)
        self.ball(px, x, y, r, BONE)
        self.ball(px, x + sin(t * 0.21) * r * 0.82, y - 1, r, 0x050612)


class Core(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        mood = self.mood
        color = GOLD if mood.tool > 0.25 else MINT if mood.heat > 0.3 else ICE
        self.light(px, self.cx, self.cy, round(self.r), color, 0.7 + 0.16 * sin(3 * t))
        self.sphere(px, self.cx, self.cy, self.r * 0.26, color, t)
        for j in range(6):
            self.orbit(
                px,
                t * (1 + j * 0.15),
                self.r * (1 + j * 0.07),
                1.25 + 0.19 * cos(t + j),
                j * pi / 6 + t * 0.21,
                color if j % 2 else PINK,
            )


class Station(Horizon):
    def paint(self, px, t):
        self.dust(px, t)
        if self.raster:
            self.raster.earth(t, 0x1853A1, ICE, BONE)
        else:
            self.earth(px, t)
        self.station(px, t)

    def earth(self, px, t):
        y = self.h * 0.83
        for x in range(self.w):
            top = round(y + self.h * 0.45 * (x / self.w - 0.5) ** 2)
            self.rect(px, x, top, 1, self.h, 0x1853A1)
            self.dot(px, x, top, ICE)
            for j in range(top + 1, self.h):
                if noise(x * 0.08 + t * 0.14, j * 0.22) > 0.56:
                    self.dot(px, x, j, BONE, 36)

    def station(self, px, t):
        x, y, r = self.cx, self.cy, self.r
        for side in (-1, 1):
            for k in (-1, 1):
                for i in range(4):
                    a = x + side * r * (0.5 + i * 0.31)
                    b = y + k * (3 + 0.38 * r * (0.8 + 0.2 * sin(t * 0.5)))
                    self.rect(
                        px, a - r * 0.13, b - r * 0.33, r * 0.26 + 1, 0.67 * r, 0x416DBF
                    )
                    self.line(
                        px, a - r * 0.13, b - r * 0.33, a + r * 0.13, b - r * 0.33, ICE
                    )
                    self.line(px, a, b, a, y, 0x9CB6DA)
        self.line(px, x - 1.65 * r, y, x + 1.65 * r, y, BONE)
        self.rect(px, x - 2, y - r * 0.5, 5, r, 0xBCCBD7)
        self.sphere(px, x, y, r * 0.24, BONE, t * 0.4)
        self.spark(x + 2, y - r * 0.5, FIRE if sin(t * 3) > 0 else BONE)


class Terrain(Horizon):
    daylight = True

    def build(self):
        super().build()
        light = max(0, sin((self.hour - 6) * pi / 12))
        self.sun = light
        self.gradient(
            (
                mix(0x100F31, 0x438DD3, int(light * 16)),
                mix(0x8B467F, 0xFFD698, int(light * 16)),
                0x241333,
            )
        )
        self.scatter(130)
        self.light(self.base, self.w * 0.73, self.h * 0.37, round(self.r), GOLD, 0.8)
        self.ball(self.base, self.w * 0.73, self.h * 0.37, 0.33 * self.r, BONE)

    def land(self, px, t):
        colors = (0x564075, 0x332952, 0x161836)
        if self.raster:
            self.raster.land(t, *colors)
            return
        for i, color in enumerate(colors):
            for x in range(self.w):
                z = noise(x * 0.05 + t * (i + 1) * 0.08, i * 18)
                start = self.h * (0.46 + i * 0.13 + z * 0.21)
                self.rect(px, x, start, 1, self.h, color)

    def weather(self, px, t, petals=False):
        weather = self.opt.get("weather", "auto")
        wind = sin(0.19 * t)
        strength = (
            0.58 + 0.41 * sin(0.22 * t)
            if weather == "auto"
            else float(weather != "clear")
        )
        if petals:
            strength = max(0.3, strength)
        count = int(self.amount * self.detail * strength * self.w * self.h * 0.027)
        if self.raster and not petals:
            snow = weather == "snow"
            self.raster.weather(max(0, count), t, wind, snow, BONE if snow else ICE)
            return
        for i in range(count):
            z = 1 + i % 3
            x = (chance(i, 22) * self.w + z * (wind * 3 - t * 1.2)) % self.w
            y = (chance(i, 36) * self.h + t * z * (1.6 if petals else 7)) % self.h
            if petals:
                self.spark(x + 3 * sin(t + i), y, PINK if i % 2 else BONE)
            elif weather == "snow":
                self.dot(px, x, y, BONE, 40)
            else:
                self.line(px, x, y, x - 0.4, y + z, ICE, 14)


class Alien(Terrain):
    def paint(self, px, t):
        self.twinkle(px, t)
        self.sphere(px, self.w * 0.27, self.h * 0.26, self.r * 0.62, 0xB394F0, t * 0.12)
        self.sphere(px, self.w * 0.41, self.h * 0.25, self.r * 0.19, ICE, t * 0.21)
        self.land(px, t)
        for i in range(self.w // 3):
            x = chance(i, 14) * self.w
            y = self.h * (0.78 + 0.2 * chance(i, 37))
            h = self.r * (0.15 + 0.5 * chance(i, 13))
            a = x + sin(i + t * 0.8) * 2
            self.line(px, x, y, a, y - h, 0x3A8CA8)
            self.light(px, a, y - h, 3, MINT, 0.47)
            self.dot(px, a, y - h, BONE)
        self.weather(px, t)


class Tokyo(Terrain):
    def build(self):
        super().build()
        self.gradient((0x090826, 0x913480, 0x100B2F))

    def paint(self, px, t):
        for layer in range(3):
            w = 5 + layer * 4
            for i in range(-1, self.w // w + 3):
                x = i * w - (t * (layer + 1)) % w
                y = int(
                    self.h
                    * (
                        0.12
                        + 0.12 * layer
                        + 0.36 * chance(i + int(t * (layer + 1) / w), layer)
                    )
                )
                self.rect(
                    px, x, y, w - 1, self.h, (0x392750, 0x19143A, 0x090E25)[layer]
                )
                for j in range(y + 2, self.h, 3):
                    self.dot(px, x + 2, j, ICE if i % 2 else PINK, 38)
                if layer == 2:
                    self.line(px, x + w - 3, y, x + w - 3, y + 8, PINK)
                    self.light(px, x + w - 3, y + 4, 6, PINK, 0.4)
        y = int(self.h * 0.77)
        self.rect(px, 0, y, self.w, 2, 0x8882C1)
        for i in range(5):
            x = (t * 13) % (self.w + 96) - i * 19
            self.rect(px, x, y - 5, 18, 5, 0x352854)
            self.rect(px, x, y - 2, 18, 1, PINK)
            for j in range(5):
                self.rect(px, x + 1 + j * 3, y - 4, 2, 2, ICE)
        self.weather(px, t)


class Sakura(Terrain):
    def paint(self, px, t):
        self.land(px, t)
        x = self.w * 0.3
        y = self.h * 0.93
        self.line(px, x, y, x + self.r * 1.6, y + 2, DARK, 45)
        for i in range(42):
            a = pi * (0.08 + chance(i) * 0.84)
            r = self.r * (0.54 + 0.82 * chance(i, 12))
            u, v = x + cos(a) * r * 1.35, y - self.r * 0.83 - sin(a) * r
            self.line(px, x, y, x - 2, y - self.r * 0.74, DARK)
            self.line(px, x - 2, y - self.r * 0.74, u, v, DARK)
            self.ball(
                px,
                u + sin(t + i) * 0.55,
                v,
                max(1, r * 0.21),
                mix(0xB63E75, 0xFFE1ED, i % 16),
            )
        self.weather(px, t, True)


class Volcano(Terrain):
    def build(self):
        super().build()
        self.gradient((0x0B0922, 0xAC332C, 0x200B17))

    def paint(self, px, t):
        x, y = self.cx, self.h * 0.46
        self.light(px, x, y, round(self.r * 1.4), FIRE, 0.8 + 0.13 * sin(2 * t))
        for u in range(self.w):
            h = y + max(0, abs(x - u) - 3) * 0.72 + noise(u * 0.28, 4) * 3
            self.rect(px, u, h, 1, self.h, 0x201127 if u < x else DARK)
        for i in range(int(108 * self.detail * self.amount)):
            age = (t + i * 0.823) % 2.4
            vx = (chance(i) - 0.5) * self.r * 1.4
            vy = self.r * (0.45 + chance(i, 73) * 0.86)
            self.dot(
                px,
                x + vx * age,
                y - vy * age + self.r * 0.72 * age**2,
                GOLD if age < 0.8 else FIRE,
            )
        for j in range(3):
            for i in range(int(self.h - y)):
                self.dot(
                    px,
                    x + (j - 1) * i * 0.64 + sin(i * 0.4 - t),
                    y + i,
                    FIRE if i % 5 else GOLD,
                )


class Ruins(Terrain):
    def paint(self, px, t):
        self.land(px, t)
        r = self.r
        y = self.h * 0.78
        for i in range(-3, 4):
            x = self.cx + i * r * 0.5
            h = r * (1.58 if abs(i) < 2 else 0.47 + chance(i, 4))
            self.line(px, x, y, x + r * 0.63, y + 2, DARK, 56)
            self.rect(px, x - r * 0.13, y - h, r * 0.26 + 1, h, 0x473E57)
            self.rect(px, x - r * 0.13, y - h, 2, h, 0xD09876)
            self.rect(px, x - r * 0.18, y - h, r * 0.36 + 1, 2, 0xE8C590)
            for j in range(int(h * 0.6)):
                self.dot(px, x + sin(j * 0.4 + t * 0.5), y - h + j, 0x49876E)
        self.rect(px, self.cx - r * 0.75, y - r * 1.78, r * 1.5, 3, 0xD8A984)
        for i in range(3):
            self.rect(
                px,
                self.cx - (1.7 + i * 0.1) * r,
                y + i * 2,
                (3.4 + i * 0.2) * r,
                2,
                0x594159 - i * 0x100810,
            )
        for i in range(14):
            self.light(
                px, (i * 19 + t * 2) % self.w, y + sin(t + i) * 2, 6, 0xC6F3E2, 0.14
            )
        self.weather(px, t)
