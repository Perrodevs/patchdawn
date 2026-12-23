"""Periodic, seeded Milky Way density and extinction fields, in terminal cells."""

import math
import random

from continuum_code.worlds.ton618 import bell


class Noise:
    """Smooth value noise with an integral number of knots around the sky."""

    def __init__(self, rng):
        self.grid = [rng.uniform(-1, 1) for _ in range(4096)]

    def sample(self, u, y, knots):
        x = u * knots
        i, j = math.floor(x), math.floor(y)
        a, b = x - i, y - j
        a *= a * (3 - 2 * a)
        b *= b * (3 - 2 * b)
        p, q = (i % knots) * 71 + j * 157, ((i + 1) % knots) * 71 + j * 157
        g = self.grid
        return (1 - b) * ((1 - a) * g[p & 4095] + a * g[q & 4095]) + b * (
            (1 - a) * g[(p + 157) & 4095] + a * g[(q + 157) & 4095]
        )

    def fbm(self, u, y, knots):
        return (
            self.sample(u, y, knots)
            + 0.52 * self.sample(u, 2 * y + 7, 2 * knots)
            + 0.26 * self.sample(u, 4 * y + 11, 4 * knots)
            + 0.13 * self.sample(u, 8 * y + 5, 8 * knots)
        )


class Field:
    def __init__(self, width, height, inset, aspect, options):
        self.w = width
        self.center = (height + inset) / 2
        self.radius = (
            max(2, min(width * 0.112, (height - inset) * aspect * 0.215))
            * options["mw_scale"]
        )
        self.aspect = aspect
        self.tilt = math.tan(math.radians(options["mw_tilt"]))
        self.dust = options["mw_dust"]
        self.core = options["mw_core"]
        self.noise = Noise(random.Random(options["mw_seed"]))
        self.knots = max(5, round(width / self.radius))

    def column(self, x):
        """Wrap longitude smoothly. The central dust lane splits into wisps."""
        u = (x % self.w) / self.w
        a = math.tau * (u - 0.57)
        bend = self.tilt * self.w * math.sin(a) / math.tau + self.radius * (
            0.11 * math.sin(3 * a) + 0.06 * math.sin(5 * a)
        )
        bulge = self.core * math.exp(3.2 * (math.cos(a) - 1))
        k = self.knots
        n = self.noise
        warp = n.fbm(u, 0.36, k)
        lane = 0.09 + 0.23 * n.fbm(u, 4.1, k)
        breadth = 0.83 + 0.22 * bulge + 0.14 * warp
        return u, self.center - bend / self.aspect, bulge, lane, breadth

    def sample(self, column, row):
        u, axis, bulge, lane, breadth = column
        y = (row - axis) * self.aspect / self.radius
        if abs(y) > 2.6:
            return 0.0, 0.0, 0.0
        n, k = self.noise, self.knots
        v = y + 0.18 * n.sample(u, y + 6, k)
        warped = u + 0.21 * n.sample(u, v + 10, k) / k
        gas = n.fbm(warped, v * 1.25 + 15, k)
        thread = n.fbm(warped, v * 3 + 27, k * 3)
        ridge = v - lane + 0.12 * thread
        dust = (
            1.58 * bell(ridge / 0.15)
            + 1.08 * bell((ridge + 0.43 + 0.14 * gas) / 0.085)
            + max(0, thread + 0.12) * 0.94
        )
        transmission = math.exp(-self.dust * dust)
        light = (
            (0.88 + 0.78 * bulge)
            * bell(v / breadth)
            * max(0.31, 1 + 0.48 * gas + 0.38 * thread)
        )
        return light * transmission, light * (1 - transmission), gas
