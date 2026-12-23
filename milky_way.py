"""Galactic Panorama. Artistic sky viewed from within the stellar disk."""

import math
import random
from functools import lru_cache

from cell_color import DOT_START, DOT_MASKS, GLYPH, mix, pack
from galactic_field import Field

MILKY = "Milky Way"
TITLE = "Milky Way — Galactic Panorama"
SPACE = 0x030407
EMPTY = pack(0, SPACE)
DOTS = {
    n: tuple(DOT_START + i for i, mask in enumerate(DOT_MASKS) if mask.bit_count() == n)
    for n in (1, 2, 3, 6, 7, 8)
}
COLORS = (0x849FC8, 0xE8EAF2, 0xFFF1D5, 0xD6B18A, 0x624B40, 0xA45D69, 0x695A85)
DEFAULTS = {
    "mw_camera": "Cinematic Drift",
    "mw_speed": 1.0,
    "mw_position": 0,
    "mw_tilt": 4,
    "mw_scale": 1.0,
    "mw_density": 1.0,
    "mw_brightness": 1.0,
    "mw_twinkle": True,
    "mw_dust": 1.0,
    "mw_nebula": 1.0,
    "mw_core": 1.0,
    "mw_parallax": True,
    "mw_meteors": True,
    "mw_chars": "Auto",
    "mw_seed": 42,
}
STEPS = (0.0, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
VALUES = {
    "mw_camera": ("Static", "Cinematic Drift", "Deep Space Journey", "Manual"),
    "mw_speed": (0.25, 0.5, 1.0, 1.5, 2.0),
    "mw_position": tuple(range(-50, 51, 5)),
    "mw_tilt": tuple(range(-16, 17, 2)),
    "mw_scale": STEPS[1:],
    "mw_density": STEPS,
    "mw_brightness": STEPS,
    "mw_dust": STEPS,
    "mw_nebula": STEPS,
    "mw_core": STEPS,
    "mw_chars": ("Auto", "Braille", "ASCII"),
    "mw_seed": (1, 7, 13, 42, 89, 314, 618, 1337, 2026, 4096),
}


@lru_cache(maxsize=16384)
def light(color, level, tint, strength, gain):
    return mix(SPACE, mix(color, tint, strength), min(64, round(level * gain)), 64)


class MilkyWay:
    direct = True

    def __init__(self, width, height, options, inset=0, aspect=2.04):
        self.w, self.h = width, height
        self.inset = inset
        self.opt = options
        self.field = Field(width, height, inset, aspect, options)
        self.layers = [[], [], []]
        self.baked = [EMPTY] * (width * height)
        self.marks = []
        self.key = None

    def bind(self, react, mode):
        self.react = react
        self.braille = not self.opt["ascii"] and (
            self.opt["mw_chars"] == "Braille"
            or self.opt["mw_chars"] == "Auto"
            and mode in ("truecolor", "256")
        )
        self._populate()

    def _populate(self):
        o = self.opt
        rng = random.Random(o["mw_seed"] + 91)
        draw = rng.random
        gas = o["mw_nebula"] if o["nebula"] else 0
        density = o["mw_density"] if o["stars"] else 0
        bright = o["mw_brightness"]
        for x in range(self.w):
            col = self.field.column(x + 0.5)
            for y in range(self.h):
                d, shadow, hue = self.field.sample(col, y + 0.5)
                haze = min(1.5, d + 0.11 * shadow) * gas
                sky = (
                    0x695A85 if hue < -0.22 else (0xA45D69 if hue > 0.75 else 0x849FC8)
                )
                if shadow > d:
                    sky = 0x624B40
                level = min(13, round(5 * haze))
                phase = draw()
                if level:
                    self.marks.append((x, y * self.w, phase, sky, level))
                weight = density * (0.022 + 1.55 * d)
                pick, mag, shade = draw(), draw(), draw()
                if pick >= min(0.98, weight) or not bright:
                    continue
                near = mag > 0.98 or (d < 0.06 and mag > 0.76)
                layer = 2 if near else int(mag > 0.76)
                color = COLORS[
                    0
                    if shade < 0.15
                    else 1
                    if shade < 0.35
                    else 2
                    if shade < 0.69
                    else 3
                ]
                if abs(hue) > 0.66 and shade < 0.45 and gas:
                    color = mix(color, sky, min(16, round(10 * gas)))
                size = min(8, 1 + int(weight * (0.45 + phase) * 1.65))
                if near:
                    glyph = GLYPH["+" if mag > 0.997 else "·"]
                elif self.braille:
                    group = DOTS[6 if 4 <= size <= 5 else size]
                    glyph = group[int(phase * len(group))]
                else:
                    glyph = GLYPH[" .,:;~=*#"[size]]
                power = min(
                    64,
                    round(bright * (7 + 15 * mag**2 + 18 * min(1, d) + 24 * mag**14)),
                )
                self.layers[layer].append((x, y * self.w, phase, color, power, glyph))

    def _paint(self, buf, offsets, clock, tint, strength, gain):
        key = (round(offsets[0] * 16), tint, strength, gain)
        if key != self.key:
            self.key = key
            self.baked[:] = [EMPTY] * len(buf)
            offset = key[0] / 16
            for x, row, p, color, level in self.marks:
                i = row + (x - math.floor(offset + p)) % self.w
                self.baked[i] = pack(0, light(color, level, tint, strength, gain))
            self._stars(self.baked, 0, offset, 0, tint, strength, gain)
        buf[:] = self.baked
        for layer in (1, 2):
            self._stars(buf, layer, offsets[layer], clock, tint, strength, gain)

    def _stars(self, buf, layer, offset, clock, tint, strength, gain):
        flicker = layer and self.opt["mw_twinkle"]
        for x, row, p, color, power, glyph in self.layers[layer]:
            i = row + (x - math.floor(offset + p)) % self.w
            if flicker:
                power += round((2 + layer) * math.sin(clock * (0.72 + p) + p * 29))
            ink = light(color, power, tint, strength, gain)
            buf[i] = pack(ink, buf[i] >> 32, glyph)
