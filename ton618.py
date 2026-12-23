"""An artistic, inclined accretion disk. All distances are in shadow radii."""

import math
import random

# Each sample contains a static light field, an orbital phase and a rotation
# rate. Only sampled areas of the disk are animated, never the empty sky.
RAMP = "  ...,,::;~~--==++**##%%@@"
SPARKS = ".:+=*#%@"


def bell(x):
    return math.exp(-x * x) if abs(x) < 3 else 0.0


class Ton618:
    def __init__(self, width, height, options, inset=0, aspect=2.04):
        self.w, self.h = width, height
        self.aspect = aspect
        self.r = max(1.3, min(width / 10.7, (height - inset) * aspect / 4))
        self.origin = (height + inset) * 0.5
        self.shadow = []
        self.ambient = options["nebula"]
        self.projection = None
        self.projected = []
        self.mask = []
        self.void = [0] * (width * height)
        self.sky = [0] * (width * height)
        self.disk, self.stars, self.dust = [], [], []
        self.detail = options["quality"] == "high" and not options["low_power"]
        self.ascii = options["ascii"]
        rng = random.Random(618)
        sky = random.Random(42)
        for j in range(height):
            for i in range(width):
                n = j * width + i
                x = (i + 0.5 - width / 2) / self.r
                y = (j + 0.5 - self.origin) * self.aspect / self.r
                v = y + 0.156 * x
                # World space stays fixed while the disk moves across the sky.
                if options["stars"] and sky.random() < 0.018:
                    self.stars.append((n, sky.random() ** 4, sky.random() * math.tau))
                if self.ambient and sky.random() < 0.26:
                    swirl = math.sin(x * 1.38 + v * 1.7 + 0.7 * math.cos(x)) * 0.36
                    haze = bell((v + 0.58 * x + swirl) / 0.51) * bell(
                        (abs(x) - 3) / 2.8
                    )
                    if sky.random() < haze:
                        self.sky[n] = 2 + int(5 * sky.random() * haze)
                if abs(x) > 6 or abs(y) > 3.3:
                    continue
                radius = math.hypot(x, y)
                if radius < 1.03:
                    self.shadow.append(n)
                # The near side crosses the shadow. The far side bends up into
                # a bright arc with a fainter, inverted secondary image below.
                plane = v - 0.36 + 0.036 * x * x
                f = abs(x)
                phi = math.atan2(v, x)
                edge = math.hypot(x * 0.93, v)
                t = edge - 1.035
                grain = rng.random()
                ray = math.sin(plane * 49 + 1.7 * math.sin(x * 1.8)) * 0.09
                spread = 0.085 + 0.023 * f + 0.014 * f * f
                core = bell(plane / spread)
                band = (1.01 * core + 0.54 * bell(plane / (spread * 2.65))) * bell(
                    f / 3.58
                )
                band *= 0.75 + 0.42 * bell((f - 1.6) / 1.4) + ray
                if radius < 1 and abs(plane) > 0.20:
                    continue
                if radius < 1:
                    band = max(
                        band * bell(plane / 0.17),
                        1.65 * bell(plane / max(0.099, 1.85 / self.r)),
                    )
                glow = 0
                if radius >= 1:
                    arc = 1.27 if v < 0 else 0.96
                    arc *= 1 - 0.18 * math.cos(phi)
                    glow = arc * (
                        0.7 * bell((t - 0.065) / 0.12)
                        + 0.66 * bell((t - 0.32) / 0.34)
                        + 0.38 * bell((t - 0.72) / 0.51)
                    )
                    glow *= 0.88 + 0.14 * math.sin(68 * t + phi * 2)
                    glow += 0.39 * bell((radius - 1.015) / 0.054)
                    band += (
                        0.47
                        * bell((v + 0.42 - 0.024 * f * f) / (0.12 + f * 0.08))
                        * bell((f - 2.35) / 2.0)
                    )
                flux = band + glow
                if flux > 0.05:
                    orbit = 1 + (0.42 * f if band > glow else max(t, 0))
                    phase = (
                        math.atan2(plane * 6.2, x) * 3 + plane * 34
                        if band > glow
                        else phi * 3 + edge * 38
                    )
                    light = flux * (0.76 + 0.35 * grain) * 17.5
                    if light > 1.45:
                        self.disk.append((n, light, phase, 1.8 / orbit**1.5, grain))
                        continue
        rng = random.Random(29)
        count = min(180, int(width * height * options["particles"] / 4200))
        for _ in range(count):
            self.dust.append(
                (
                    rng.uniform(1.12, 5.0),
                    rng.random() * math.tau,
                    rng.uniform(0.6, 1.15),
                )
            )

    def project(self, scale, cx, cy):
        # Resample the immutable orbital field, never a previous frame.
        layout = (scale, cx, cy)
        if self.projection == layout:
            return
        self.projection = layout
        if scale == 1 and cx == self.w / 2 and cy == self.origin:
            self.projected, self.mask = self.disk, self.shadow
            return
        xs = [int(cx + (i + 0.5 - self.w / 2) * scale) for i in range(self.w)]
        ys = [int(cy + (j + 0.5 - self.origin) * scale) for j in range(self.h)]
        points = {}
        for n, light, phase, rate, grain in self.disk:
            x, y = xs[n % self.w], ys[n // self.w]
            if 0 <= x < self.w and 0 <= y < self.h:
                m = y * self.w + x
                if m not in points or points[m][1] < light:
                    points[m] = (m, light, phase, rate, grain)
        self.projected = list(points.values())
        self.mask = [
            ys[n // self.w] * self.w + xs[n % self.w]
            for n in self.shadow
            if 0 <= xs[n % self.w] < self.w and 0 <= ys[n // self.w] < self.h
        ]

    def sample(self, buf, clock, power, activity, *, progress=0, options=None, jets=0):
        chat = progress > 0
        scale = 1.0
        cx, cy = self.w / 2, self.origin
        if chat:
            scale += progress * (options["scale"] - 1)
            cx += self.w * progress * (0.18 if self.w >= 90 else 0.09)
            cy += progress * (self.h * 0.59 - self.origin)
        self.project(scale, cx, cy)
        buf[:] = self.sky
        sin = math.sin
        for n, g, phase in self.stars:
            b = 0.78 + 0.21 * sin(phase + clock * 0.83)
            buf[n] = 26 + int(min(7, (1 + g * 7) * b))
            if (
                g > 0.78
                and b > 0.78
                and 0 < n % self.w < self.w - 1
                and self.w <= n < len(buf) - self.w
            ):
                for k in (n - 1, n + 1, n - self.w, n + self.w):
                    if not buf[k]:
                        buf[k] = 27
        # A slower foreground layer persists even with the disk switched off.
        for r, a, g in self.dust[::7]:
            i = int((a / math.tau * self.w + g * clock) % self.w)
            j = int((r * 0.2 * self.h + 1.4 * sin(a + clock * 0.25)) % self.h)
            n = j * self.w + i
            if not buf[n]:
                buf[n] = 26 + int(3 * g)
        if chat and not options["conversation"]:
            return
        for n in self.mask:
            buf[n] = 0
        r_view = self.r * scale
        for n, light, phase, rate, grain in self.projected:
            a = phase - rate * clock
            wave = sin(a) * 0.15
            if self.detail:
                wave += sin(a * 2.3 + grain * 4) * 0.067
            buf[n] = max(0, min(25, int(light * power * (0.96 + wave))))
        for idx, (r, a, g) in enumerate(self.dust):
            if idx % 3 and not activity:
                continue
            theta = a + clock * 1.15 / (r**1.5)
            x = r * math.cos(theta)
            v = r * sin(theta) * 0.19
            if v < 0 and abs(x) < 1.15:
                continue
            i = int(cx + x * r_view)
            j = int(cy + (v - 0.156 * x) * r_view / self.aspect)
            if 0 <= i < self.w and 0 <= j < self.h:
                n = j * self.w + i
                buf[n] = max(buf[n], min(25, int(g * power * 18)))

        if jets > 0.02:
            for j in range(self.h):
                distance = (j + 0.5 - cy) * self.aspect / r_view
                if not 1.05 < abs(distance) < 4.5:
                    continue
                x = int(cx + distance * r_view * 0.156)
                wave = 0.82 + 0.18 * sin(10 * abs(distance) - 8 * clock)
                light = jets * wave * min(1, (4.5 - abs(distance)) / 2)
                for dx in range(-2, 3):
                    if 0 <= x + dx < self.w:
                        n = j * self.w + x + dx
                        buf[n] = max(buf[n], int(25 * light / (1 + abs(dx) * 1.8)))
