"""Continuum Singularity Engine. No TTY I/O, subprocesses or background timers."""

import math
import os
import time
from functools import lru_cache

from ton618 import RAMP, SPARKS, Ton618

THEMES = {"TON 618": Ton618}
DEFAULTS = {
    "theme": "TON 618",
    "ambient": True,
    "stars": True,
    "nebula": True,
    "particles": 28,
    "speed": 1.0,
    "intensity": 1.0,
    "palette": "solar",
    "reactive": True,
    "ascii": False,
    "color": "auto",
    "conversation": True,
    "fps": 20,
    "adaptive": True,
    "quality": "high",
    "low_power": False,
    "pause_busy": False,
    "motion": True,
}
PALETTES = {
    "solar": (
        "0a0416",
        "351269",
        "701eaf",
        "b929b8",
        "fb3966",
        "fc6228",
        "ffaf38",
        "ffe59b",
        "fffced",
    ),
    "violet": (
        "090516",
        "291550",
        "4d2594",
        "7731e4",
        "ac4bff",
        "ee65ea",
        "ffa3e5",
        "ffcfff",
        "fffaff",
    ),
    "blue": (
        "05061a",
        "221152",
        "412397",
        "6437fa",
        "425aff",
        "169fff",
        "49d4ff",
        "a6efff",
        "f5ffff",
    ),
    "gold": (
        "100610",
        "331135",
        "792656",
        "bf3b32",
        "fa6620",
        "ff942e",
        "ffce61",
        "ffedaa",
        "fffff2",
    ),
    "red": (
        "120611",
        "371330",
        "632246",
        "9c243b",
        "c43541",
        "e5553a",
        "f77d57",
        "ffc7a4",
        "ffe9dc",
    ),
}
BASIC = (
    "000000",
    "b52b32",
    "40a452",
    "bf802b",
    "374eb0",
    "a537ae",
    "309c9d",
    "d0d0d0",
    "676767",
    "ff5656",
    "74ed80",
    "ffdf64",
    "727aff",
    "ea75f3",
    "67e4fd",
    "ffffff",
)


def rgb(code):
    return tuple(bytes.fromhex(code))


def depth(mode="auto"):
    env = os.environ
    term = env.get("TERM", "").lower()
    if env.get("NO_COLOR") or term == "dumb":
        return "mono"
    if mode != "auto":
        return mode
    if (
        env.get("COLORTERM", "").lower() in ("truecolor", "24bit")
        or env.get("WT_SESSION")
        or any(x in term for x in ("direct", "kitty", "ghostty"))
        or env.get("TERM_PROGRAM") in ("iTerm.app", "vscode", "ghostty", "WezTerm")
    ):
        return "truecolor"
    return (
        "256"
        if "256color" in term or env.get("TERM_PROGRAM") == "Apple_Terminal"
        else "16"
    )


@lru_cache(maxsize=512)
def ink(color, mode):
    if mode == "mono":
        return ""
    r, g, b = color
    if mode == "truecolor":
        return f"\033[38;2;{r};{g};{b}m"
    if mode == "256":
        steps = (0, 95, 135, 175, 215, 255)
        a, c, d = (min(range(6), key=lambda i, x=x: abs(x - steps[i])) for x in color)
        return f"\033[38;5;{16 + a * 36 + c * 6 + d}m"
    index = min(
        range(16), key=lambda i: sum((u - v) ** 2 for u, v in zip(color, rgb(BASIC[i])))
    )
    return f"\033[{(30 if index < 8 else 90) + index % 8}m"


def backdrop(mode):
    return {
        "truecolor": "\033[48;2;3;2;8m",
        "256": "\033[48;5;16m",
        "16": "\033[40m",
        "mono": "",
    }[mode]


@lru_cache(maxsize=48)
def paints(palette, mode, ascii_only):
    points = list(map(rgb, PALETTES[palette]))
    chars = RAMP + (SPARKS if ascii_only else "·:+=*✧✦+")
    codes = []
    for i in range(len(RAMP)):
        k = (len(points) - 1) * i / (len(RAMP) - 1)
        lo = int(k)
        tint = tuple(
            round(x + (y - x) * (k - lo))
            for x, y in zip(points[lo], points[min(8, lo + 1)])
        )
        codes.append(ink(tint, mode))
    codes.extend(
        ink(rgb(c), mode)
        for c in (
            "493e77",
            "7360a5",
            "9256d2",
            "996fc8",
            "cc84fe",
            "ecadff",
            "f7d0ff",
            "fff3ff",
        )
    )
    return chars, codes


class Reaction:
    def __init__(self):
        self.state = "IDLE"
        self.since = self.last = time.monotonic()
        self.phase = 0
        self.speed = 1.0

    def set(self, state):
        if state != self.state:
            self.since = time.monotonic()
            self.state = state

    def step(self, now, options):
        dt = max(0, min(0.2, now - self.last))
        self.last = now
        age = now - self.since
        if self.state in ("SUCCESS", "ERROR", "CANCELLED") and age > 0.95:
            self.state = "IDLE"
        state = self.state if options["reactive"] else "IDLE"
        rate = {
            "THINKING": 2.3,
            "EXECUTING": 2.8,
            "STREAMING": 0.2,
            "CANCELLED": 0.18,
        }.get(state, 1.0)
        self.speed += (rate - self.speed) * (1 - math.exp(-dt * 5))
        self.phase += dt * self.speed * options["speed"]
        power = options["intensity"]
        palette = options["palette"]
        if state == "THINKING":
            palette = "gold"
            power *= 1 + 0.22 * min(1, age * 2)
        elif state == "EXECUTING":
            palette = "blue"
            power *= 1.12 + 0.12 * math.sin(6 * age)
        elif state == "WAITING FOR APPROVAL":
            palette = "gold"
            power *= 0.97 + 0.12 * math.cos(3 * age)
        elif state == "ERROR":
            palette = "red"
            power *= 0.88 + 0.12 * math.sin(17 * age)
        elif state == "SUCCESS":
            power *= 1 + 0.5 * math.exp(-age * 4)
        return self.phase, power, palette, state in ("THINKING", "EXECUTING")


class Engine:
    """Double buffer of light indices. Emit contiguous changed cells only."""

    def __init__(self, options, react=None):
        self.options = options
        self.react = react or Reaction()
        self.region = None
        self.due = 0.0
        self.elapsed = 0
        self.frames = self.bytes = 0
        self.mode = depth(options["color"])
        self.hz = options["fps"]
        self.last_palette = None
        self.slow = bool(
            os.getenv("SSH_CONNECTION") or os.getenv("SSH_TTY") or options["low_power"]
        )
        self.motion = options["motion"] and not os.getenv("CONTINUUM_REDUCE_MOTION")

    def clear(self):
        self.region = None
        self.due = 0

    def draw(self, top, left, width, height, *, now=None, force=False):
        if width < 1 or height < 1 or self.react.state == "STREAMING":
            return ""
        start = time.perf_counter()
        now = time.monotonic() if now is None else now
        region = (top, left, width, height)
        new = region != self.region
        if not new and not force and (now < self.due or not self.motion):
            return ""
        if new:
            self.scene = THEMES[self.options["theme"]](width, height, self.options)
            self.front = [-1] * (width * height)
            self.back = [0] * (width * height)
            self.region = region
        clock, power, palette, active = self.react.step(now, self.options)
        if not self.motion:
            clock, power, palette, active = (
                0,
                self.options["intensity"],
                self.options["palette"],
                False,
            )
        self.scene.sample(self.back, clock, power, active)
        chars, codes = paints(palette, self.mode, self.options["ascii"])
        repaint = self.last_palette != palette
        self.last_palette = palette
        chunks = []
        last = -2
        color = ""
        for n, idx in enumerate(self.back):
            if idx == self.front[n] and not (repaint and idx):
                continue
            if last + 1 != n or n % width == 0:
                chunks.append(f"\033[{top + n // width};{left + n % width}H")
            if idx and color != codes[idx]:
                color = codes[idx]
                chunks.append(color)
            chunks.append(chars[idx])
            last = n
        self.front, self.back = self.back, self.front
        output = backdrop(self.mode) + "".join(chunks) + "\033[0m" if chunks else ""
        size = len(output.encode())
        self.frames += 1
        self.bytes += size
        spent = time.perf_counter() - start
        self.elapsed += spent
        ceiling = min(6, self.options["fps"]) if self.slow else self.options["fps"]
        # Full repaints after a resize include the static field and the entire
        # backdrop. Base the sustained rate on incremental updates.
        cost = 0 if new else max(spent * 5, size / (64000 if self.slow else 340000))
        self.hz = (
            max(1, min(ceiling, int(1 / max(0.001, cost))))
            if self.options["adaptive"]
            else ceiling
        )
        self.due = now + 1 / self.hz
        return output
