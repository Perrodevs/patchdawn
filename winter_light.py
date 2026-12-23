"""Time of day, weather and light for Winter Wonderland. No drawing or I/O."""

import math
import random
import time
from itertools import pairwise

SUNRISE, SUNSET = 7.0, 17.6

# hour, zenith, middle, horizon, ambient, direct light, stars, lamps
KEYS = (
    (0.0, (5, 9, 30), (12, 21, 54), (27, 40, 82), (76, 98, 152), (0, 0, 0), 1.0, 1.0),
    (5.4, (7, 11, 35), (17, 25, 62), (38, 46, 92), (78, 98, 152), (0, 0, 0), 0.9, 1.0),
    (
        6.5,
        (28, 35, 85),
        (92, 72, 130),
        (214, 128, 142),
        (112, 100, 146),
        (60, 34, 30),
        0.3,
        0.9,
    ),
    (
        7.4,
        (70, 104, 168),
        (206, 150, 176),
        (255, 198, 146),
        (156, 142, 170),
        (120, 84, 58),
        0.0,
        0.55,
    ),
    (
        9.0,
        (66, 126, 200),
        (138, 184, 224),
        (232, 224, 214),
        (176, 186, 206),
        (112, 100, 80),
        0.0,
        0.2,
    ),
    (
        12.0,
        (46, 114, 200),
        (112, 172, 226),
        (204, 226, 240),
        (186, 200, 222),
        (118, 114, 104),
        0.0,
        0.1,
    ),
    (
        15.0,
        (54, 112, 192),
        (128, 172, 216),
        (226, 220, 214),
        (178, 184, 206),
        (118, 102, 82),
        0.0,
        0.2,
    ),
    (
        16.6,
        (66, 82, 156),
        (214, 138, 132),
        (255, 182, 104),
        (148, 126, 156),
        (128, 74, 40),
        0.0,
        0.6,
    ),
    (
        17.5,
        (42, 42, 106),
        (152, 78, 128),
        (250, 128, 84),
        (108, 88, 138),
        (84, 38, 28),
        0.15,
        0.9,
    ),
    (
        18.5,
        (16, 20, 62),
        (54, 46, 104),
        (118, 74, 118),
        (84, 90, 144),
        (10, 4, 8),
        0.7,
        1.0,
    ),
    (20.0, (5, 9, 30), (12, 21, 54), (27, 40, 82), (76, 98, 152), (0, 0, 0), 1.0, 1.0),
    (24.0, (5, 9, 30), (12, 21, 54), (27, 40, 82), (76, 98, 152), (0, 0, 0), 1.0, 1.0),
)

# snow, wind, haze, cloud cover, cloud speed
WEATHER = {
    "Clear Sky": (0.0, 0.18, 0.0, 0.08, 0.35),
    "Light Snow": (0.36, 0.26, 0.05, 0.34, 0.5),
    "Moderate Snow": (0.72, 0.38, 0.17, 0.58, 0.8),
    "Heavy Snow": (1.25, 0.5, 0.34, 0.8, 1.1),
    "Cloudy": (0.05, 0.32, 0.1, 0.86, 0.8),
    "Blizzard": (1.9, 1.0, 0.56, 0.95, 2.6),
}
# Dynamic weather drifts to a neighbor, never from clear sky to a blizzard.
NEXT = {
    "Clear Sky": ("Clear Sky", "Light Snow", "Cloudy"),
    "Light Snow": ("Light Snow", "Moderate Snow", "Clear Sky", "Cloudy"),
    "Moderate Snow": ("Moderate Snow", "Light Snow", "Heavy Snow"),
    "Heavy Snow": ("Heavy Snow", "Moderate Snow", "Blizzard"),
    "Cloudy": ("Cloudy", "Light Snow", "Clear Sky"),
    "Blizzard": ("Heavy Snow", "Heavy Snow", "Blizzard"),
}
SPELL = 240  # seconds between dynamic weather changes


def smooth(t):
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def daylight(hour):
    """Interpolated keyframe. Every material in the scene reads this light."""
    hour %= 24
    for left, right in pairwise(KEYS):
        if left[0] <= hour <= right[0]:
            t = smooth((hour - left[0]) / (right[0] - left[0]))
            colors = [lerp(left[i], right[i], t) for i in range(1, 6)]
            return (*colors, *(left[i] + (right[i] - left[i]) * t for i in (6, 7)))
    raise ValueError("Invalid hour.")


def sun_track(hour):
    """Horizontal progress and height, both 0 to 1. None below the horizon."""
    t = (hour % 24 - SUNRISE + 0.5) / (SUNSET - SUNRISE + 0.7)
    return (t, math.sin(math.pi * t)) if 0 <= t <= 1 else None


def moon_track(hour):
    t = ((hour - 17.7) % 24) / 13.0
    return (t, math.sin(math.pi * t)) if 0 <= t <= 1 else None


def local_hour():
    now = time.localtime()
    return now.tm_hour + now.tm_min / 60 + now.tm_sec / 3600


class Climate:
    """Eased hour and weather. Lives outside the scene, so resizes keep it."""

    def __init__(self):
        self.hour = None
        self.start = None
        self.elapsed = 0.0
        self.levels = None
        self.spell = SPELL
        self.sky = self.chosen = None
        self.rng = random.Random()
        self.gust = 0.0

    def target_hour(self, options):
        mode = options["winter_time"]
        if mode == "fixed":
            return float(options["winter_hour"])
        if mode == "accelerated":
            return (self.start + self.elapsed * 0.4 / options["winter_cycle"]) % 24
        return local_hour()

    def step(self, dt, options, *, still=False):
        if self.start is None:
            self.start = local_hour()
        if options["winter_time"] == "accelerated":
            self.elapsed += dt
        target = self.target_hour(options)
        if self.hour is None or still:
            self.hour = target
        else:
            # Follow the shorter way around the clock. Mode changes sweep the
            # light across the scene and never jump.
            gap = (target - self.hour + 12) % 24 - 12
            if abs(gap) < 0.05:
                self.hour = target
            else:
                self.hour = (self.hour + gap * (1 - math.exp(-dt * 1.7))) % 24

        if self.chosen != options["winter_weather"]:
            self.chosen = self.sky = options["winter_weather"]
            self.spell = SPELL
        if options["winter_dynamic"]:
            self.spell -= dt
            if self.spell <= 0:
                self.spell = SPELL * self.rng.uniform(0.7, 1.4)
                self.sky = self.rng.choice(NEXT[self.sky])
        else:
            self.sky = self.chosen
        wanted = WEATHER[self.sky]
        if self.levels is None or still:
            self.levels = wanted
        else:
            self.levels = lerp(self.levels, wanted, 1 - math.exp(-dt * 0.55))
        self.gust += dt

    @property
    def wind(self):
        """Slow gusts from unrelated periods. Positive blows to the right."""
        t = self.gust
        wave = 0.62 + 0.25 * math.sin(t * 0.23) + 0.13 * math.sin(t * 0.61 + 1.3)
        return self.levels[1] * wave
