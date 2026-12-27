"""PatchDawn Singularity Engine. No TTY I/O, subprocesses or background timers."""

import math
import os
import time
from functools import lru_cache

from continuum_code.terminal import accessibility
from continuum_code.worlds.engine.cell_color import encode
from continuum_code.worlds.gallery import catalog
from continuum_code.worlds.milky_way import milky_way
from continuum_code.worlds.ton618 import RAMP, SPARKS, Ton618
from continuum_code.worlds.winter.winter import Memory, WinterWonderland
from continuum_code.worlds.wr124.wr124 import THEME as WR124
from continuum_code.worlds.wr124.wr124 import StellarGenesis

WINTER = "Winter Wonderland"
# A world either returns indexed light, like TON 618, or sets direct = True and
# packs its own glyph, ink and paper per cell. Both use the same Engine.
THEMES = {
    "TON 618": Ton618,
    WINTER: WinterWonderland,
    milky_way.MILKY: milky_way.MilkyWay,
    WR124: StellarGenesis,
    **catalog.WORLDS,
}
DEFAULTS = {
    **milky_way.DEFAULTS,
    **catalog.DEFAULTS,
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
    "universe": True,
    "jets": True,
    "focus": False,
    "chat_intensity": 0.3,
    "scale": 0.7,
    "transition": 0.6,
    "fps": 20,
    "adaptive": True,
    "quality": "high",
    "low_power": False,
    "pause_busy": False,
    "motion": True,
    "winter_time": "real",
    "winter_hour": 20,
    "winter_cycle": 10,
    "winter_weather": "Light Snow",
    "winter_dynamic": False,
    "winter_snow": 1.0,
    "winter_snow_speed": 1.0,
    "winter_wind": 1.0,
    "winter_clouds": 1.0,
    "winter_smoke": True,
    "winter_lights": True,
    "winter_reflections": True,
    "winter_meteors": True,
    "wr124_quality": "cinematic",
    "wr124_camera": "orbit",
    "wr124_camera_speed": 1.0,
    "wr124_x": 0.0,
    "wr124_y": 0.0,
    "wr124_tilt": 0,
    "wr124_scale": 1.0,
    "wr124_density": 1.0,
    "wr124_filaments": 1.0,
    "wr124_core": 1.0,
    "wr124_wind": 1.0,
    "wr124_wind_speed": 1.0,
    "wr124_turbulence": 1.0,
    "wr124_dust": 1.0,
    "wr124_stars": 1.0,
    "wr124_diffraction": 1.0,
    "wr124_pulses": True,
    "wr124_parallax": True,
    "wr124_saturation": 1.0,
    "wr124_seed": 4,
    "wr124_glyphs": "braille",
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


def ink(color, mode):
    """Text color on the shared paper, after the display preferences."""
    return _ink(accessibility.tone(color), mode)


@lru_cache(maxsize=512)
def _ink(color, mode):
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
    if accessibility.light():
        r, g, b = accessibility.PAPER
        return {
            "truecolor": f"\033[48;2;{r};{g};{b}m",
            "256": "\033[48;5;255m",
            "16": "\033[107m",
            "mono": "",
        }[mode]
    return {
        "truecolor": "\033[48;2;3;2;8m",
        "256": "\033[48;5;16m",
        "16": "\033[40m",
        "mono": "",
    }[mode]


@lru_cache(maxsize=48)
def paints(palette, mode, ascii_only):
    points = list(map(rgb, PALETTES[palette])) if isinstance(palette, str) else palette
    chars = RAMP + (SPARKS if ascii_only else "·.:+*✧✦+")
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
        self.power = None
        self.colors = None
        self.jets = 0.0
        # Worlds with continuous motion keep it here across resizes and options.
        self.memory = Memory()
        # Replies written so far. Drawing pauses during each one.
        self.replies = 0

    def set(self, state):
        if state != self.state:
            self.since = time.monotonic()
            self.state = state
            self.replies += state == "STREAMING"

    def step(self, now, options):
        dt = max(0, min(0.2, now - self.last))
        self.last = now
        age = max(0, now - self.since)
        if self.state in ("SUCCESS", "ERROR", "CANCELLED") and age > (
            2.6 if self.state == "ERROR" else 0.95
        ):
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
        blend = 1 - math.exp(-dt * 8)
        self.power = (
            power if self.power is None else self.power + (power - self.power) * blend
        )
        self.jets += (int(state == "EXECUTING" and options["jets"]) - self.jets) * blend
        return self.phase, self.power, palette, state in ("THINKING", "EXECUTING")

    def tones(self, palette, gain, dt, animate):
        target = tuple(
            tuple(min(255, v * math.sqrt(gain)) for v in rgb(c))
            for c in PALETTES[palette]
        )
        if not animate or self.colors is None:
            self.colors = target
        else:
            blend = 1 - math.exp(-max(0, dt) * 9)
            self.colors = tuple(
                tuple(x + (y - x) * blend for x, y in zip(a, b))
                for a, b in zip(self.colors, target)
            )
        return tuple(tuple(round(v) for v in point) for point in self.colors)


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
        self._cost = self._write_time = 0.0
        self._repaint = True
        self.last_palette = None
        self.slow = bool(
            os.getenv("SSH_CONNECTION") or os.getenv("SSH_TTY") or options["low_power"]
        )
        self.motion = options["motion"] and not os.getenv("CONTINUUM_REDUCE_MOTION")

        self.world = options["theme"]
        self.next_world = None
        self.focused = True
        self.opening = False
        self.fade_start = self.fade_length = 0
        self.detail = 0.55 if self.slow else 1.0
        self.cpu_sample = time.monotonic(), time.process_time()

    def set_focused(self, focused):
        """Stop the visual clock only. Model work and text can continue."""
        if self.focused == focused:
            return
        self.focused = focused
        now = time.monotonic()
        if not focused:
            self._paused_at = now
            return
        paused = max(0, now - self._paused_at)
        if self.next_world is not None:
            self.next_world += paused
        if self.fade_length:
            self.fade_start += min(paused, max(0, now - self.fade_start))
        self.react.last = now
        self.cpu_sample = now, time.process_time()
        self.invalidate()

    def reveal(self, now, opening=False):
        if self.motion and not self.slow and self.options["transition"]:
            self.opening = opening
            self.fade_start = now
            self.fade_length = self.options["transition"] * (2 if opening else 1)

    def clear(self):
        self.region = None
        self.scene = None
        self.front = self.back = []
        self.due = 0

    def invalidate(self):
        self._repaint = True
        if self.region:
            self.front[:] = [-1] * len(self.front)
        self.lines = {}
        self.due = 0

    def record_write(self, seconds):
        """Time spent sending the last frame to the TTY, outside draw()."""
        self._write_time = seconds

    def _schedule(self, now, spent, size, repaint):
        ceiling = min(6, self.options["fps"]) if self.slow else self.options["fps"]
        self.hz = ceiling
        if self.options["adaptive"]:
            if repaint:
                # A one-off full screen says little about the next delta.
                self._cost = 0.0
            else:
                # Local bytes alone are a poor signal for terminal speed.
                # Allow brief palette bursts, but back off for sustained CPU
                # or blocking writes. Retain the conservative SSH/power limit.
                traffic = size / 64000 if self.slow else min(1 / 15, size / 340000)
                cost = max(spent * 4, self._write_time * 2, traffic)
                self._cost += (cost - self._cost) * 0.25
                budget = max(self._cost, traffic if self.slow else 0.0)
                self.hz = max(1, min(ceiling, int(1 / max(0.001, budget))))
        self._write_time = 0.0
        self.due = now + 1 / self.hz

    def _text(self, lines, top, left, first, end):
        runs = [
            f"\033[{top + row};{left}H" + ink(rgb(tint), self.mode) + text
            for row, (_, text, tint) in lines.items()
            if first <= row < end
        ]
        return backdrop(self.mode) + "".join(runs) + "\033[0m" if runs else ""

    def draw(
        self,
        top,
        left,
        width,
        height,
        *,
        now=None,
        force=False,
        chat=False,
        transition_start=None,
        inset=0,
        aspect=2.04,
        lines=None,
        clip=(0, 0),
    ):
        """Each opaque row prefix is (occupied cells, text, foreground RGB).
        Header, menus and the input dock can reserve entire rows with clip.
        """
        if width < 1 or height < 1 or self.react.state == "STREAMING":
            return ""
        start = time.perf_counter()
        now = time.monotonic() if now is None else now
        region = (top, left, width, height)
        opt = self.options
        lines = lines or {}
        first, tail = clip
        if not self.focused:
            # A resize or new response may still need text while in the
            # background. Never construct a scene or advance particles here.
            if (
                not force
                and self.region == region
                and self.lines == lines
                and self.clip == clip
            ):
                return ""
            self.lines = lines
            self.clip = clip
            return self._text(lines, top, left, first, height - tail)

        interval = opt.get("rotation", 0)
        if self.motion and not self.slow and interval and self.world in THEMES:
            if self.next_world is None:
                self.next_world = now + interval
            elif now >= self.next_world:
                worlds = tuple(THEMES)
                self.world = worlds[(worlds.index(self.world) + 1) % len(worlds)]
                self.next_world = now + interval
                self.region = None
                self.reveal(now)
        else:
            self.world = opt["theme"]
        visible = (
            self.world in THEMES
            and opt["ambient"]
            and not accessibility.light()
            and (
                not chat
                or (
                    width >= 32 and height >= 9 and opt["universe"] and not opt["focus"]
                )
            )
        )
        new = region != self.region or self.geometry != (inset, aspect, visible)
        busy = self.react.state in ("THINKING", "EXECUTING")
        moving = self.motion and not (busy and opt["pause_busy"])
        if (
            not new
            and not self._repaint
            and not force
            and self.clip == clip
            and (now < self.due or not moving or not visible)
        ):
            if self.lines == lines:
                return ""
            # Editing the same opaque spans does not expose any pixels. Leave
            # the animation deadline alone, even during a burst of text.
            if self.lines.keys() == lines.keys() and all(
                self.lines[row][0] == run[0] for row, run in lines.items()
            ):
                delta = {
                    row: run for row, run in lines.items() if self.lines[row] != run
                }
                self.lines = lines
                return self._text(delta, top, left, first, height - tail)
        if new:
            self.scene = (
                THEMES[self.world](width, height, opt, inset, aspect)
                if visible
                else None
            )
            if getattr(self.scene, "direct", False):
                self.scene.bind(self.react, self.mode)
            self.front = [-1] * (width * height)
            self.back = [0] * (width * height)
            self.region = region
            self.geometry = inset, aspect, visible
            self.lines = {}
        dt = now - self.react.last
        direct = getattr(self.scene, "direct", False)
        if opt["adaptive"] and now - self.cpu_sample[0] >= 1:
            cpu = time.process_time()
            load = (cpu - self.cpu_sample[1]) / (now - self.cpu_sample[0])
            self.cpu_sample = now, cpu
            if load > 0.38:
                self.detail = max(0.35, self.detail - 0.15)
            elif load < 0.2:
                self.detail = min(0.55 if self.slow else 1.0, self.detail + 0.05)
        fade = 1.0
        if self.fade_length:
            fade = min(1.0, max(0.0, (now - self.fade_start) / self.fade_length))
            fade = fade * fade * (3 - 2 * fade)
            if fade == 1:
                self.fade_length = 0
        cover = ()
        if direct:
            # A paused frame must retain the content underneath overlays.
            if not opt["pause_busy"] and (lines or first or tail):
                cover = tuple(
                    width
                    if row < first or row >= height - tail
                    else min(width, lines[row][0])
                    if row in lines
                    else 0
                    for row in range(height)
                )
            self.scene.cover = cover
            self.scene.detail = self.detail if self.motion else 1.0
            self.scene.fade = fade
            self.scene.advance(dt, not self.motion)
        clock, power, palette, active = self.react.step(now, opt)
        progress = float(chat)
        if (
            chat
            and transition_start is not None
            and opt["transition"]
            and self.motion
            and not self.slow
        ):
            t = min(1, max(0, (now - transition_start) / opt["transition"]))
            progress = t * t * (3 - 2 * t)
        if not self.motion:
            clock, power, palette, active = 0, opt["intensity"], opt["palette"], False
        if chat and palette == "solar":
            palette = "violet"
        power *= 1 + (1 / opt["intensity"] - 1) * progress
        gain = 1 + (opt["chat_intensity"] - 1) * progress
        if chat and active:
            gain = min(1, gain * 1.8)
        if visible:
            if self.mode == "mono":
                power *= math.sqrt(gain)
            if cover and all(span == width for span in cover):
                pass  # The entire scene is covered by text or menus.
            elif moving or new or not self.motion:
                self.scene.sample(
                    self.back,
                    clock,
                    power,
                    active,
                    progress=progress,
                    options=opt,
                    jets=self.react.jets if self.motion else 0,
                )
            else:
                self.back[:] = self.samples
            if opt["pause_busy"]:
                if new:
                    self.samples = [0] * len(self.back)
                self.samples[:] = self.back
        else:
            self.back[:] = [0] * len(self.back)
        if self.fade_length:
            # Open from the horizon on launch. Later transitions sweep across
            # the new world. Text overlays are composed after the reveal.
            if self.opening:
                border = int((1 - fade) * height / 2) * width
                if border:
                    self.back[:border] = self.back[-border:] = [0] * border
            else:
                cut = int(fade * width)
                for row in range(height):
                    self.back[row * width + cut : (row + 1) * width] = [0] * (
                        width - cut
                    )
        tones = self.react.tones(palette, gain * fade, dt, moving)
        if not direct:
            chars, codes = paints(tones, self.mode, opt["ascii"])
            changes = [
                not self.last_palette or prev != cur
                for prev, cur in zip(self.last_palette or codes, codes)
            ]
            self.last_palette = codes

        # Resolve the occupied cells before diffing. A wide glyph reserves
        # both columns. Revealed cells are repainted even on a frozen sky.
        for row, (span, _, _) in lines.items():
            index = row * width
            self.back[index : index + span] = [-2] * span
        old_first, old_tail = getattr(self, "clip", (0, 0))
        self.clip = clip
        if first:
            self.back[: first * width] = [-2] * (first * width)
        if tail:
            self.back[-tail * width :] = [-2] * (tail * width)
        chunks = []
        last = -2
        color = ""
        if direct:
            chunks = encode(
                self.front, self.back, width, top, left, self.mode, opt["ascii"], cover
            )
            if chunks and self.mode not in ("mono", "16"):
                # Text rows below rely on the shared dark paper.
                chunks.append(backdrop(self.mode))
        for n, idx in enumerate(() if direct else self.back):
            if idx < 0 or (idx == self.front[n] and (not idx or not changes[idx])):
                continue
            if last + 1 != n or n % width == 0:
                chunks.append(f"\033[{top + n // width};{left + n % width}H")
            if idx and color != codes[idx]:
                color = codes[idx]
                chunks.append(color)
            chunks.append(chars[idx])
            last = n
        for row, run in lines.items():
            if first <= row < height - tail and (
                self.lines.get(row) != run or not old_first <= row < height - old_tail
            ):
                _, text, tint = run
                chunks.extend(
                    (f"\033[{top + row};{left}H", ink(rgb(tint), self.mode), text)
                )
        self.lines = lines
        self.front, self.back = self.back, self.front
        output = backdrop(self.mode) + "".join(chunks) + "\033[0m" if chunks else ""
        size = len(output.encode())
        self.frames += 1
        self.bytes += size
        spent = time.perf_counter() - start
        self.elapsed += spent
        self._schedule(now, spent, size, new or self._repaint)
        self._repaint = False
        return output
