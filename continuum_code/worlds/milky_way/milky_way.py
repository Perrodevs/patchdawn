"""Galactic Panorama. Artistic sky viewed from within the stellar disk."""

import math
import random
from functools import lru_cache

from continuum_code.worlds.engine.cell_color import (
    DOT_MASKS,
    DOT_START,
    GLYPH,
    mix,
    pack,
)
from continuum_code.worlds.milky_way.galactic_field import Field

MILKY = "Milky Way"
TITLE = "Milky Way — Galactic Panorama"
SPACE = 0x030407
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
    "mw_seed": 1,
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
        self.baked = [0] * (width * height)
        self.marks = []
        self.key = None

    def bind(self, react, mode):
        if not hasattr(react, "galactic_camera"):
            react.galactic_camera = Camera()
        self.camera = react.galactic_camera
        self.space = SPACE if mode == "truecolor" else 0
        self.base = [pack(0, self.space)] * (self.w * self.h)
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
                level = min(13, round(4 * haze))
                phase = draw()
                if level:
                    self.marks.append((x, y * self.w, phase, sky, level))
                weight = density * (0.027 + 2.65 * d)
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
                size = min(8, 1 + int(weight * (0.35 + phase) * 1.04))
                if near:
                    glyph = GLYPH[
                        "+" if mag > 0.997 else "." if o["mw_chars"] == "ASCII" else "·"
                    ]
                elif self.braille:
                    group = DOTS[6 if 4 <= size <= 5 else size]
                    glyph = group[int(phase * len(group))]
                else:
                    glyph = GLYPH[" .,:;~=*#"[size]]
                power = min(
                    64,
                    round(bright * (14 + 23 * mag**2 + 24 * min(1, d) + 25 * mag**14)),
                )
                self.layers[layer].append((x, y * self.w, phase, color, power, glyph))

    def _paint(self, buf, offsets, clock, tint, strength, gain, pulse):
        key = (round(offsets[0] * 16), tint, strength, gain)
        if key != self.key:
            self.key = key
            self.baked[:] = self.base
            offset = key[0] / 16
            for x, row, p, color, level in self.marks:
                i = row + (x - math.floor(offset + p)) % self.w
                if self.space:
                    self.baked[i] = pack(0, light(color, level, tint, strength, gain))
                elif p < 0.18 * level:
                    self.baked[i] = pack(
                        light(color, level * 3, tint, strength, gain), 0, GLYPH["."]
                    )
            self._stars(self.baked, 0, offset, 0, tint, strength, gain)
        buf[:] = self.baked
        for layer in (1, 2):
            self._stars(buf, layer, offsets[layer], clock, tint, strength, pulse)

    def _stars(self, buf, layer, offset, clock, tint, strength, gain):
        flicker = layer and self.opt["mw_twinkle"]
        for x, row, p, color, power, glyph in self.layers[layer]:
            i = row + (x - math.floor(offset + p)) % self.w
            if flicker:
                power += round((2 + layer) * math.sin(clock * (0.72 + p) + p * 29))
            ink = light(color, power, tint, strength, gain)
            buf[i] = pack(ink, buf[i] >> 32, glyph)

    def _meteor(self, buf, age, gain):
        if not 0 <= age < 1.4:
            return
        t = age / 1.4
        length = max(2, min(12, self.w // 13))
        for j in range(length):
            x = int(self.w * (0.16 + 0.68 * t)) - j
            y = self.inset + int((self.h - self.inset) * (0.12 + 0.31 * x / self.w))
            if 0 <= x < self.w and 0 <= y < self.h:
                idx = y * self.w + x
                color = light(
                    0xFFF1D5,
                    64 * (1 - j / length) * math.sin(math.pi * t) ** 0.5,
                    0,
                    0,
                    gain,
                )
                buf[idx] = pack(color, buf[idx] >> 32, GLYPH["*" if j == 0 else "."])

    def advance(self, dt, still):
        self.still = still
        state = self.react.state if self.opt["reactive"] and not still else "IDLE"
        dt = 0 if still else max(0, min(0.25, dt))
        self.camera.respond(state, dt, self.react.since)
        self.camera.step(dt, self.opt, self.w, still)

    def sample(self, buf, clock, power, activity, *, progress=0, options=None, jets=0):
        gain = (
            self.opt["intensity"] * (1 - progress)
            + math.sqrt(self.opt["chat_intensity"]) * progress
        )
        cam = self.camera
        glow = cam.glow if not self.still and self.opt["reactive"] else 0
        # Preserve hue on the coarse xterm cube without brightening text cells.
        gain += min(1, glow / 12) * progress * 0.12
        # Quantize the diffuse field, leaving the moving foreground independent.
        pulse = round(gain * power / self.opt["intensity"] * 16) / 16
        gain = round(gain * 24) / 24
        self._paint(
            buf,
            cam.offsets(self.w),
            cam.time,
            cam.tint if glow >= 0.5 else 0,
            round(glow),
            gain,
            pulse,
        )
        if self.opt["mw_meteors"] and not self.still:
            age = (cam.time + 17) % 51
            if self.opt["reactive"] and cam.since_success < 1.4:
                age = cam.since_success
            self._meteor(buf, age, gain)


class Camera:
    """Store only fractional longitudes and elapsed time across resizes."""

    def __init__(self):
        self.time = 0.0
        self.turns = [0.0, 0.0, 0.0]
        self.origin = None
        self.rate = 1.0
        self.glow = 0.0
        self.tint = 0
        self.success_event = None
        self.since_success = 2.0

    def respond(self, state, dt, since):
        tint, strength, rate = {
            "THINKING": (0xFFAB2C, 11, 1.45),
            "EXECUTING": (0x387BFF, 13, 1.9),
            "WAITING FOR APPROVAL": (0xFFB644, 9, 0.85),
            "SUCCESS": (0xFFF1D5, 6, 1.1),
            "ERROR": (0xF35459, 11, 0.9),
            "CANCELLED": (0, 0, 0.25),
        }.get(state, (0, 0, 1.0))
        self.since_success += dt
        if state == "SUCCESS" and since != self.success_event:
            self.since_success = 0
            self.success_event = since
        blend = 1 - math.exp(-dt * 5)
        self.rate += (rate - self.rate) * blend
        if strength and tint != self.tint:
            self.tint = (
                tint
                if self.glow < 0.5
                else mix(self.tint, tint, max(1, round(16 * blend)))
            )
            if all(
                abs((self.tint >> bit & 255) - (tint >> bit & 255)) < 6
                for bit in (0, 8, 16)
            ):
                self.tint = tint
        target = strength
        self.glow += (target - self.glow) * blend

    def step(self, dt, o, width, still):
        target = o["mw_position"] / 100
        if self.origin is None or still:
            self.origin = target
        else:
            distance = (target - self.origin + 0.5) % 1 - 0.5
            self.origin += (
                distance * (1 - math.exp(-dt * 4))
                if abs(distance) * width > 0.03
                else distance
            )
        self.time += dt * self.rate
        mode = o["mw_camera"]
        if mode == "Manual":
            for i, v in enumerate(self.turns):
                distance = (v + 0.5) % 1 - 0.5
                self.turns[i] = (
                    0
                    if still or abs(distance) * width < 0.03
                    else distance * math.exp(-dt * 3)
                )
            return
        if mode == "Static":
            return
        journey = mode == "Deep Space Journey"
        delta = dt * o["mw_speed"] * (0.32 if journey else 0.14) / width
        for i, depth in enumerate((1, 2.1, 5.4) if journey else (1, 1.35, 2.1)):
            speed = 1 + (depth - 1) * self.rate if o["mw_parallax"] else 1
            self.turns[i] = (self.turns[i] + delta * speed) % 1

    def offsets(self, width):
        return tuple((self.origin + v) * width for v in self.turns)
