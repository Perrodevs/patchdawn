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
    def __init__(self, width, height, options):
        self.w, self.h = width, height
        self.r = max(1.3, min(width / 10.7, height * 0.51))
        self.sky = [0] * (width * height)
        self.disk, self.stars, self.dust = [], [], []
        self.detail = options["quality"] == "high" and not options["low_power"]
        self.ascii = options["ascii"]
        rng = random.Random(618)
        for j in range(height):
            for i in range(width):
                n = j * width + i
                x = (i + 0.5 - width / 2) / self.r
                y = (j + 0.5 - height * 0.498) * 2.04 / self.r
                v = y + 0.136 * x
                radius = math.hypot(x, y)
                # The near side crosses the shadow. The far side bends up into
                # a bright arc with a fainter, inverted secondary image below.
                plane = v - 0.36 + 0.018 * x * x
                f = abs(x)
                phi = math.atan2(v, x)
                edge = math.hypot(x * 0.93, v)
                t = edge - 1.035
                grain = rng.random()
                ray = math.sin(plane * 49 + 1.7 * math.sin(x * 1.8)) * 0.09
                spread = 0.085 + 0.027 * f + 0.019 * f * f
                core = bell(plane / spread)
                band = (1.28 * core + 0.59 * bell(plane / (spread * 2.65))) * bell(
                    f / 3.58
                )
                band *= 0.69 + 0.41 * bell((f - 1.6) / 1.4) + ray
                if radius < 1 and abs(plane) > 0.20:
                    continue
                if radius < 1:
                    band = max(
                        band * bell(plane / 0.17),
                        1.65 * bell(plane / max(0.099, 1.85 / self.r)),
                    )
                glow = 0
                if radius >= 1:
                    arc = 1.07 if v < 0 else 0.62
                    arc *= 1 - 0.18 * math.cos(phi)
                    glow = arc * (
                        0.7 * bell((t - 0.065) / 0.12)
                        + 0.59 * bell((t - 0.32) / 0.34)
                        + 0.38 * bell((t - 0.72) / 0.51)
                    )
                    glow *= 0.88 + 0.14 * math.sin(68 * t + phi * 2)
                    glow += 0.39 * bell((radius - 1.015) / 0.054)
                    band += (
                        0.39
                        * bell((abs(v) - 0.14 - 0.054 * f) / (0.11 + f * 0.10))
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
                    light = flux * (0.73 + 0.37 * grain) * 17.5
                    if light > 1.45:
                        self.disk.append((n, light, phase, 1.8 / orbit**1.5, grain))
                        continue
                if radius < 1.06:
                    continue
                if options["nebula"]:
                    swirl = math.sin(x * 1.38 + v * 1.7 + 0.7 * math.cos(x)) * 0.36
                    haze = bell((v + 0.58 * x + swirl) / 0.48) * bell((f - 3) / 2.8)
                    if rng.random() < 0.34 * haze:
                        self.sky[n] = 1 + int(4 * grain * haze)
                if options["stars"] and rng.random() < 0.022:
                    self.stars.append((n, grain**4, rng.random() * math.tau))
        count = min(180, int(width * height * options["particles"] / 4200))
        for _ in range(count):
            self.dust.append(
                (
                    rng.uniform(1.12, 5.0),
                    rng.random() * math.tau,
                    rng.uniform(0.6, 1.15),
                )
            )

    def sample(self, buf, clock, power, activity):
        buf[:] = self.sky
        sin = math.sin
        for n, light, phase, rate, grain in self.disk:
            a = phase - rate * clock
            wave = sin(a) * 0.15
            if self.detail:
                wave += sin(a * 2.3 + grain * 4) * 0.067
            buf[n] = max(0, min(25, int(light * power * (0.96 + wave))))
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
        for idx, (r, a, g) in enumerate(self.dust):
            if idx % 3 and not activity:
                continue
            theta = a + clock * 1.15 / (r**1.5)
            x = r * math.cos(theta)
            v = r * sin(theta) * 0.19
            if v < 0 and abs(x) < 1.15:
                continue
            i = int(self.w / 2 + x * self.r)
            j = int(self.h * 0.498 + (v - 0.136 * x) * self.r / 2.04)
            if 0 <= i < self.w and 0 <= j < self.h:
                n = j * self.w + i
                buf[n] = max(buf[n], min(25, int(g * power * 18)))
