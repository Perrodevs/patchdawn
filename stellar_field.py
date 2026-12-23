"""Procedural fields for nebulae. Tileable noise and perceptual color ramps.

Every texture is a flat 256 by 256 list that wraps on both axes, so a sample
costs one index. Domain warps, polar projection and time are offsets into it.
"""

import math
import random
from functools import lru_cache

N = 256


def _smooth(size, cells):
    step = size / cells
    out = []
    for i in range(size):
        p = i / step
        k = int(p)
        t = p - k
        out.append((k, (k + 1) % cells, t * t * (3 - 2 * t)))
    return out


def octave(rng, cells):
    """One periodic layer of value noise at full resolution."""
    grid = [[rng.random() for _ in range(cells)] for _ in range(cells)]
    axis = _smooth(N, cells)
    rows = [[r[a] + (r[b] - r[a]) * t for a, b, t in axis] for r in grid]
    out = []
    for a, b, t in axis:
        s = 1 - t
        out.extend([x * s + y * t for x, y in zip(rows[a], rows[b])])
    return out


def spread(values):
    """Map ranks to 0..1, so every seed has the same share of light and void."""
    ranked = sorted(values[::17])
    low, high = ranked[len(ranked) // 100], ranked[-len(ranked) // 100]
    gain = 1 / max(1e-6, high - low)
    return [min(1.0, max(0.0, (v - low) * gain)) for v in values]


@lru_cache(maxsize=2)
def textures(seed):
    """Smooth clouds, ridged filaments and fine ridges for one seed."""
    rng = random.Random(seed * 7919 + 124)
    waves = [octave(rng, cells) for cells in (4, 8, 16, 32, 64)]
    cloud = spread(
        [
            a * 0.5 + b * 0.27 + c * 0.14 + d * 0.09
            for a, b, c, d in zip(waves[0], waves[1], waves[2], waves[3])
        ]
    )
    # A crest appears where each octave crosses its midpoint. Finer crests are
    # weighted by the coarser ones, which keeps detail inside the filaments.
    ridge = []
    for a, b, c in zip(waves[1], waves[2], waves[3]):
        p = 1 - abs(a + a - 1)
        q = 1 - abs(b + b - 1)
        s = 1 - abs(c + c - 1)
        p *= p
        q *= q * p
        ridge.append(p * 0.6 + q * 0.7 + s * s * q * 0.5)
    fine = []
    for a, b in zip(waves[3], waves[4]):
        p = 1 - abs(a + a - 1)
        q = 1 - abs(b + b - 1)
        fine.append(p * p * 0.75 + q * q * p * 0.45)
    return cloud, spread(ridge), spread(fine)


# Oklab keeps lightness even while two palettes cross.


def _linear(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def to_lab(color):
    r, g, b = (_linear(int(color[i : i + 2], 16)) for i in (0, 2, 4))
    x = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    y = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    z = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * x + 0.7936177850 * y - 0.0040720468 * z,
        1.9779984951 * x - 2.4285922050 * y + 0.4505937099 * z,
        0.0259040371 * x + 0.7827717662 * y - 0.8086757660 * z,
    )


# Display gamma by lookup. Colors only need eight bits.
GAMMA = [
    round(255 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))
    for v in (i / 1023 for i in range(1024))
]


def to_rgb(light, a, b):
    x = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3
    y = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3
    z = (light - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return tuple(
        GAMMA[0 if v <= 0 else 1023 if v >= 1 else int(v * 1023)]
        for v in (
            4.0767416621 * x - 3.3077115913 * y + 0.2309699292 * z,
            -1.2684380046 * x + 2.6097574011 * y - 0.3413193965 * z,
            -0.0041960863 * x - 0.7034186147 * y + 1.7076147010 * z,
        )
    )


def ramp(stops, count):
    """Evenly spaced Oklab colors between hexadecimal stops."""
    points = [to_lab(c) for c in stops]
    out = []
    for i in range(count):
        p = i / (count - 1) * (len(points) - 1)
        k = min(len(points) - 2, int(p))
        t = p - k
        out.append(
            tuple(x + (y - x) * t for x, y in zip(points[k], points[k + 1]))
        )
    return out
