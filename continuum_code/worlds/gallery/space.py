"""Saturn, a pulsar, two galaxies, the Pillars of Creation and an incursion."""

import math
import random
from functools import lru_cache

from continuum_code.worlds.engine.cell_color import mix
from continuum_code.worlds.gallery.canvas import (
    RAND,
    Scene,
    chance,
    cloud,
    ease,
    noise,
    ramp,
)

TAU = 2 * math.pi
WIDE, TALL = 144, 72
# Longitude and latitude of simplified coastlines.
LAND = (
    (
        "-168,66 -156,71 -128,70 -95,72 -82,73 -62,60 -55,52 -66,44 -75,38 -81,31 "
        "-80,25 -84,30 -97,27 -97,20 -90,21 -87,16 -83,9 -78,8 -86,12 -95,16 "
        "-105,20 -112,28 -117,33 -124,41 -124,48 -135,58 -152,59 -165,55 -160,60"
    ),
    "-45,60 -22,70 -20,81 -60,82 -70,77 -54,68",
    (
        "-78,8 -62,11 -50,1 -35,-6 -39,-17 -48,-27 -57,-37 -65,-42 -68,-54 -74,-50 "
        "-71,-20 -81,-5"
    ),
    (
        "-17,15 -16,28 -6,35 10,37 20,32 33,31 43,12 51,11 40,-5 40,-16 33,-27 "
        "20,-34 12,-17 9,3 -7,5"
    ),
    "44,-16 50,-15 47,-25 44,-24",
    (
        "-9,37 -9,43 -1,45 2,51 9,55 5,60 15,69 28,71 60,69 75,73 105,77 140,73 "
        "180,69 178,63 163,58 157,51 155,59 137,54 131,43 127,38 121,39 121,30 "
        "109,20 105,10 103,2 99,9 94,16 88,22 80,14 77,8 72,20 62,25 57,26 50,30 "
        "59,22 52,15 43,13 35,28 36,36 27,37 23,37 19,42 13,45 17,40 12,42 8,44 "
        "0,39"
    ),
    "-6,50 1,51 -2,58 -6,56",
    "130,32 140,35 143,43 139,38",
    "96,5 105,-6 103,-1",
    "109,1 117,6 117,-3 111,-3",
    "132,-2 147,-7 139,-8",
    (
        "114,-22 122,-17 130,-12 136,-12 142,-11 146,-19 153,-27 149,-38 139,-36 "
        "131,-31 115,-34"
    ),
    "167,-46 174,-41 178,-38 172,-44",
)
BAY = "-94,60 -80,63 -78,53 -88,56"


def _inside(shape, x, y):
    hit = False
    a, b = shape[-1]
    for c, d in shape:
        if (d > y) != (b > y) and x < (a - c) * (y - d) / (b - d) + c:
            hit = not hit
        a, b = c, d
    return hit


@lru_cache(maxsize=1)
def earth():
    """Colors, city lights and cracks of a simplified Earth, by latitude row."""

    def points(text):
        return [tuple(map(float, p.split(","))) for p in text.split()]

    shapes = [(points(s), index) for index, s in enumerate(LAND)]
    boxes = [
        (min(p[0] for p in s), max(p[0] for p in s), s, index) for s, index in shapes
    ]
    bay = points(BAY)
    ground, lights, cracks = [], [], []
    for row in range(TALL):
        lat = 90 - (row + 0.5) * 180 / TALL
        colors, cities, faults = [], [], []
        for col in range(WIDE):
            lon = (col + 0.5) * 360 / WIDE - 180
            wobble = noise(col * 0.6, row * 0.6, 5)
            land = lat < -71 + 3 * wobble or (
                not _inside(bay, lon, lat)
                and any(a <= lon <= b and _inside(s, lon, lat) for a, b, s, _ in boxes)
            )
            grain = noise(col * 0.45, row * 0.45, 9)
            if land:
                dry = (13 < lat < 33 and -17 < lon < 62) or (
                    -31 < lat < -19 and 117 < lon < 143
                )
                color = 0xC9A86A if dry else mix(0x2F7D3C, 0x7C8F45, int(grain * 16))
                if abs(lat) < 11:
                    color = mix(0x1F6E35, color, 5)
                cold = max(0.0, min(1.0, (abs(lat) - 58 + 9 * grain) / 14))
                if lon < -20 and lat > 60 and lon > -72:
                    cold = 1.0
                color = mix(color, 0xEEF5FA, round(cold * 16))
            else:
                color = mix(0x0E3E86, 0x1B6DB4, round(16 * (0.3 + 0.5 * grain)))
                if lat > 78:
                    color = 0xDCEAF4
            colors.append(color)
            cities.append(land and abs(lat) < 62 and chance(col, row, 3) > 0.72)
            faults.append(1 - abs(2 * cloud(col * 0.16, row * 0.16, 31, 3) - 1) * 2.4)
        ground.append(colors)
        lights.append(cities)
        cracks.append(faults)
    return ground, lights, cracks


@lru_cache(maxsize=8)
def globe(radius, roll, sunlight, k):
    """Each visible pixel with its longitude, latitude row and light."""
    out = []
    sx, sy, sz = sunlight
    c, s = math.cos(roll), math.sin(roll)
    reach = math.ceil(radius)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            x, y = dx / radius, dy * k / radius
            r = x * x + y * y
            if r >= 1:
                continue
            z = math.sqrt(1 - r)
            u, v = x * c + y * s, y * c - x * s
            light = x * sx + y * sy + z * sz
            row = int((math.asin(max(-1, min(1, v))) / math.pi + 0.5) * TALL * 0.999)
            col = int(math.atan2(u, z) / TAU * WIDE)
            out.append((dx, dy, col, row, light, r**4))
    return tuple(out)


class Incursion(Scene):
    """Two Earths drift together, break against each other and begin again."""

    seed = 616
    CYCLE = 170.0

    def build(self):
        self.gradient((0x05040F, 0x0B0716, 0x150A1C))
        self.scatter(150)
        w, h = self.w, self.h
        self.calm = self.base[:]
        self.mist = []
        if self.opt["nebula"]:
            for y in range(h):
                for x in range(w):
                    v = cloud(x / 34, y / 22, 8)
                    if v > 0.46:
                        self.mist.append((y * w + x, int((v - 0.46) * 150)))
        self.level = -1
        self.ground, self.lights, self.cracks = earth()
        self.radius = max(3.0, min(w * 0.17, (h - self.top) * 0.33))

    def paint(self, px, t):
        cycle = (t / self.CYCLE + 0.3) % 1
        # Approach, contact, light, and two new worlds.
        near = ease(cycle / 0.52)
        touch = max(0.0, min(1.0, (cycle - 0.5) / 0.36))
        flare = ease((cycle - 0.8) / 0.08) * (1 - ease((cycle - 0.9) / 0.1))
        if cycle > 0.9:
            near = touch = 0.0
        level = round(20 * max(near * 0.7, 0.7 + 0.3 * touch if touch else 0))
        if level != self.level:
            # The sky turns red as the worlds get closer. Repaint it in steps.
            self.level = level
            self.base[:] = self.calm
            for i, part in self.mist:
                color = mix(0x2A1450, 0xB3161F, level, 20)
                self.base[i] = mix(
                    self.base[i], color, min(40, part * (8 + level) // 20), 64
                )
            px[:] = self.base
        self.twinkle(px, t)
        radius = self.radius
        gap = radius * (3.5 - 1.46 * near) - radius * 0.85 * touch
        cx = self.w / 2
        cy = self.top + (self.h - self.top) * 0.5
        tilt = 0.2
        ax, ay = math.cos(tilt), -math.sin(tilt)
        heat = max(0.0, near - 0.72) / 0.28 * 0.45 + touch * 0.75
        for side in (-1, 1):
            self._world(
                px,
                cx + side * ax * gap / 2,
                cy + side * ay * gap / 2,
                side,
                t,
                gap,
                heat,
                (ax, ay),
            )
        if heat > 0.05:
            self._contact(px, cx, cy, ax, ay, t, heat, touch, gap)
        if flare > 0.01:
            part = int(flare * 58)
            px[:] = [mix(c, 0xFFE9D0, part, 64) for c in px]

    def _world(self, px, x, y, side, t, gap, heat, axis):
        radius = round(self.radius, 1)
        # Both worlds are lit from the front left, like a pair seen from space.
        cells = globe(radius, 0.35 * side, (-0.45, -0.4, 0.8), self.k)
        spin = int(t * 1.1 * side) + (52 if side < 0 else 92)
        drift = int(t * 0.45)
        w, h = self.w, self.h
        x, y = round(x), round(y)
        self.light(px, x, y, radius * 1.22, 0x5FA8FF, 0.6, 0.9)
        half = gap / 2
        for dx, dy, col, row, light, edge in cells:
            a, b = x + dx, y + dy
            if not (0 <= a < w and 0 <= b < h):
                continue
            # Distance from this point to the plane between both worlds.
            facing = half + side * (dx * axis[0] + dy * axis[1])
            if facing < 0:
                continue
            lon = (col * side + spin) % WIDE
            color = self.ground[row][lon]
            puff = RAND[(((lon + drift) >> 2) * 53 + (row >> 1) * 977) % 4096]
            if puff > 0.74:
                color = mix(color, 0xF4F8FF, 9 if puff > 0.87 else 5)
            if light < 0.12:
                color = mix(color, 0x02040C, 14)
                if self.lights[row][lon]:
                    color = 0xFFC875
            else:
                color = mix(0x050816, color, min(20, int(4 + light * 19)), 20)
            if edge > 0.45:
                color = mix(color, 0x8CC8FF, int(edge * 7))
            if heat > 0:
                close = 1 - facing / (radius * (0.35 + 1.5 * heat))
                if close > 0:
                    fault = self.cracks[row][lon] + close * 0.55 - 0.62
                    if fault > 0:
                        color = mix(
                            color,
                            0xFFE08A if fault > 0.42 else 0xFF6A1F,
                            min(16, int(5 + fault * 30)),
                        )
                    else:
                        color = mix(color, 0x5A1410, int(close * 9))
            px[b * w + a] = color

    def _contact(self, px, cx, cy, ax, ay, t, heat, touch, gap):
        radius = self.radius
        # Half the height of the lens where the two worlds overlap.
        lens = math.sqrt(max(0.0, radius**2 - (gap / 2) ** 2))
        glow = 0.25 + 0.5 * heat
        self.light(px, cx, cy, round(radius * (0.5 + heat), 1), 0xFF5A24, glow, 1.6)
        for n in range(-int(lens), int(lens) + 1):
            hot = 1 - abs(n) / (lens + 1)
            wave = noise(n * 0.4, t * 1.5) * 2 - 1
            x, y = cx - ay * n + wave * ax * 2, cy + ax * n
            self.dot(px, x, y, 0xFFF3C8, 30 + 34 * hot)
            self.dot(px, x + 1, y, 0xFFB347, 44 * hot + 12)
            self.dot(px, x - 1, y, 0xFFB347, 44 * hot + 12)
        if touch:
            for ring in range(3):
                age = (t * 0.07 + ring / 3) % 1
                size = radius * (0.8 + 2.4 * age)
                for n in range(int(size * 4)):
                    a = n / (size * 4) * TAU
                    u, v = math.cos(a) * size * 0.26, math.sin(a) * size
                    self.dot(
                        px,
                        cx + u * ax - v * ay,
                        cy + (u * ay + v * ax) / self.k,
                        0xFFA060,
                        26 * (1 - age) * min(1, touch * 4),
                    )
        count = int(260 * self.amount * (0.12 + touch))
        for n in range(count):
            speed = 0.05 + 0.09 * RAND[n]
            age = (t * speed + RAND[n + 900]) % 1
            side = 1 if RAND[n + 1800] < 0.5 else -1
            v = side * (lens + radius * age * (0.6 + 2.2 * RAND[n + 2700]))
            u = (RAND[n + 400] - 0.5) * radius * (0.2 + 2.6 * age)
            color = 0xFFD890 if age < 0.25 else 0xFF7A30 if age < 0.6 else 0x7A3A34
            self.dot(
                px, cx + u * ax - v * ay, cy + u * ay + v * ax, color, 64 - 44 * age
            )


class Saturn(Scene):
    seed = 6

    def build(self):
        self.gradient((0x05060F, 0x0A0A18, 0x100C1C))
        self.scatter(170)
        w, h = self.w, self.h
        self.cx, self.cy = w / 2, self.top + (h - self.top) * 0.5
        self.r = r = max(3.0, min(w * 0.17, (h - self.top) * 0.31))
        self.roll, self.open = -0.3, 0.3
        self.c, self.s = math.cos(self.roll), math.sin(self.roll)
        bands = ramp(
            (0xA98C62, 0xD9BE8C, 0xC2A06C, 0xEBD6A6, 0xF4E4BC, 0xD8B67E, 0xB9935F),
            TALL,
        )
        self.skin = [
            [
                mix(
                    bands[row],
                    0x8A6A44,
                    int(9 * noise(col * 0.12, row * 0.8, 3) * noise(row * 0.7, 2, 8)),
                )
                for col in range(WIDE)
            ]
            for row in range(TALL)
        ]
        self.front = []
        reach = int(r * 2.4)
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                x, y = int(self.cx) + dx, int(self.cy) + dy
                if not (0 <= x < w and 0 <= y < h):
                    continue
                u = dx * self.c + dy * self.k * self.s
                v = (dy * self.k * self.c - dx * self.s) / self.open
                d = math.hypot(u, v) / r
                shade = self._ring(d)
                if not shade:
                    continue
                color, part = shade
                # The planet darkens the ring behind it.
                if v < 0 and abs(u + 0.25 * r) < r * 0.93:
                    color = mix(color, 0x05060F, 12)
                i = y * w + x
                if v < 0:
                    self.base[i] = mix(self.base[i], color, part, 64)
                else:
                    self.front.append((i, color, part))
        self.grains = [
            (
                1.3 + 1.0 * self.rng.random(),
                self.rng.random() * TAU,
                self.rng.random(),
            )
            for _ in range(int(520 * self.amount))
        ]
        self.grains = [g for g in self.grains if self._ring(g[0])]

    @staticmethod
    def _ring(d):
        if not 1.25 < d < 2.3 or 1.93 < d < 2.02:
            return None
        grain = noise(d * 34, 1, 4)
        tone = mix(0x8C7656, 0xF2DFB8, int(grain * 16))
        part = 20 if d < 1.5 else 58 if d < 1.93 else 42
        return tone, int(part * (0.6 + 0.4 * grain))

    def _grains(self, px, t, front):
        glow = self.mood.heat
        for d, phase, bright in self.grains:
            a = phase + t * 0.32 / d**1.5
            v = math.sin(a)
            if (v > 0) != front:
                continue
            u, v = math.cos(a) * d * self.r, v * d * self.r * self.open
            color = mix(0xFFF3D6, 0xFFC25A, int(16 * glow))
            self.dot(
                px,
                self.cx + u * self.c - v * self.s,
                self.cy + (u * self.s + v * self.c) / self.k,
                color,
                (12 + 34 * bright**2) * (1 + 0.8 * glow),
            )

    def _moon(self, px, t, distance, size, phase, color, front):
        a = phase + t * 0.22 / distance**1.5 * 3
        if (math.sin(a) > 0) != front:
            return
        u, v = math.cos(a) * distance * self.r, math.sin(a) * distance * self.r * 0.3
        x = round(self.cx + u * self.c - v * self.s)
        y = round(self.cy + (u * self.s + v * self.c) / self.k)
        for dx, dy, col, row, light, edge in globe(size, 0, (-0.6, -0.4, 0.6), self.k):
            self.dot(
                px, x + dx, y + dy, mix(0x0A0A14, color, int(4 + 12 * max(0, light)))
            )

    def paint(self, px, t):
        self.twinkle(px, t)
        moons = (
            (2.75, max(1.2, self.r * 0.1), 1.0, 0xC9CEDA),
            (3.3, max(1.6, self.r * 0.15), 3.4, 0xE3B36A),
            (1.0 + 1.6, 1.1, 5.0, 0xF2F4FA),
        )
        for d, size, phase, color in moons:
            self._moon(px, t, d, size, phase, color, False)
        self._grains(px, t, False)
        spin = int(t * 2.2)
        x, y, w = int(self.cx), int(self.cy), self.w
        for dx, dy, col, row, light, edge in globe(
            round(self.r, 1), self.roll, (-0.55, -0.35, 0.75), self.k
        ):
            a, b = x + dx, y + dy
            if 0 <= a < w and 0 <= b < self.h:
                color = self.skin[row][(col + spin) % WIDE]
                # The rings throw a thin shadow just above the equator.
                if 28 < row < 33:
                    color = mix(color, 0x3A2A1C, 8)
                part = max(0, min(24, int(2 + light * 24)))
                px[b * w + a] = mix(0x07060E, color, part, 24)
        glow = int(10 * self.mood.heat)
        for i, color, part in self.front:
            px[i] = mix(px[i], mix(color, 0xFFD98A, glow, 24), part, 64)
        self._grains(px, t, True)
        for d, size, phase, color in moons:
            self._moon(px, t, d, size, phase, color, True)


class Pulsar(Scene):
    seed = 1919
    BINS = 360

    def build(self):
        self.gradient((0x03040E, 0x070818, 0x0A0820))
        w, h = self.w, self.h
        self.cx, self.cy = w / 2, self.top + (h - self.top) * 0.5
        size = min(w * 0.42, (h - self.top) * 0.62)
        self.size = size
        self.bins = [[] for _ in range(self.BINS)]
        gas = self.opt["nebula"]
        for y in range(h):
            for x in range(w):
                dx, dy = x - self.cx, (y - self.cy) * self.k
                d = math.hypot(dx, dy)
                i = y * w + x
                if gas:
                    # A shell of filaments left by the explosion.
                    v = cloud(x / 17, y / 14, 21)
                    rim = math.exp(-(((d / size - 1.0 - 0.5 * (v - 0.5)) / 0.38) ** 2))
                    vein = max(0, 1 - abs(2 * cloud(x / 11, y / 9, 44, 3) - 1) * 4)
                    tone = mix(0x2B4FA8, 0xC7466F, int(16 * noise(x / 40, y / 30, 3)))
                    self.base[i] = mix(
                        self.base[i], tone, int(rim * (10 + 34 * vein)), 64
                    )
                if d > 2:
                    a = int(math.atan2(dy, dx) / TAU * self.BINS) % self.BINS
                    self.bins[a].append((i, max(0.12, 1 - d / (w * 0.62)), d))
        self.scatter(190)

    def paint(self, px, t):
        self.twinkle(px, t)
        turn = t / 11 * self.BINS
        heat = self.mood.heat
        spread = 9
        for beam in (0, self.BINS / 2):
            center = turn + beam
            for n in range(int(center) - spread, int(center) + spread + 1):
                off = abs(n - center) / spread
                if off >= 1:
                    continue
                core = (1 - off) ** 2
                for i, fall, d in self.bins[n % self.BINS]:
                    part = int((0.2 + 0.8 * core) * fall * (44 + 14 * heat)) & 60
                    px[i] = mix(px[i], 0xE6F4FF if off < 0.25 else 0x6FB4FF, part, 64)
        # Magnetic field lines turn with the beams.
        axis = turn / self.BINS * TAU
        c, s = math.cos(axis), math.sin(axis)
        for loop, reach in enumerate((0.3, 0.52, 0.8)):
            for n in range(int(70 * reach) + 20):
                a = (n + 0.5) / (int(70 * reach) + 20) * math.pi
                r = self.size * reach * math.sin(a) ** 2
                u, v = r * math.cos(a), r * math.sin(a)
                flow = 0.5 + 0.5 * math.sin(a * 7 - t * 2.2 + loop)
                for side in (-1, 1):
                    self.dot(
                        px,
                        self.cx + u * c - side * v * s,
                        self.cy + (u * s + side * v * c) / self.k,
                        0x8A7BFF,
                        10 + 30 * flow,
                    )
        for ring in range(2):
            age = (t * 0.09 + ring / 2) % 1
            r = self.size * (0.1 + 1.1 * age)
            for n in range(int(r * 5)):
                a = n / (r * 5) * TAU
                self.dot(
                    px,
                    self.cx + math.cos(a) * r,
                    self.cy + math.sin(a) * r * 0.32 / self.k,
                    0x67D8F0,
                    20 * (1 - age),
                )
        pulse = 0.5 + 0.5 * math.cos(axis * 2)
        self.light(
            px, self.cx, self.cy, max(5, round(self.size * 0.3)), 0x7FB8FF, 0.8, 2.4
        )
        self.light(px, self.cx, self.cy, 3.5 + round(pulse), 0xFFFFFF, 1.4, 1.2)


class Collision(Scene):
    """Stars fall through the moving gravity of two galaxies."""

    seed = 31
    LIFE = 150.0

    def build(self):
        self.gradient((0x03030B, 0x060612, 0x0A0716))
        self.scatter(170)
        store = self.mood.store.setdefault("galaxies", {})
        count = max(120, int(430 * self.amount))
        if store.get("count") != count:
            store.clear()
            store["count"] = count
            store["rise"] = 0.6
            self._start(store)
        self.data = store
        self.clock = None

    @staticmethod
    def _start(store):
        rng = random.Random(77)
        store["time"] = 0.0
        store["cores"] = [
            [-2.1, -0.55, 0.0, 0.5, 0.05, 0.0, 1.0],
            [2.1, 0.55, 0.3, -0.62, -0.06, 0.0, 0.8],
        ]
        stars = []
        for index, core in enumerate(store["cores"]):
            tilt = (0.5, -0.9)[index]
            c, s = math.cos(tilt), math.sin(tilt)
            for n in range(store["count"]):
                r = 0.16 + 1.25 * rng.random() ** 0.8
                arm = n % 2 * math.pi + math.log(r) * 2.6 + rng.gauss(0, 0.32)
                speed = math.sqrt(core[6] * r * r / (r * r + 0.03) ** 1.5)
                x, y = r * math.cos(arm), r * math.sin(arm)
                a, b = -speed * math.sin(arm), speed * math.cos(arm)
                young = rng.random() < 0.4 + 0.3 * r
                color = (
                    (0x7FB2FF if index else 0x9FD0FF)
                    if young
                    else (0xFFC48A if index else 0xFFE2B0)
                )
                stars.append(
                    [
                        core[0] + x,
                        core[1] + y * c,
                        core[2] + y * s,
                        core[3] + a,
                        core[4] + b * c,
                        core[5] + b * s,
                        color,
                    ]
                )
        store["stars"] = stars

    def _step(self, dt):
        data = self.data
        one, two = data["cores"]
        dx, dy, dz = two[0] - one[0], two[1] - one[1], two[2] - one[2]
        pull = (dx * dx + dy * dy + dz * dz + 0.12) ** -1.5
        # Friction with the surrounding stars lets the two cores merge.
        close = 0.55 * math.exp(-(dx * dx + dy * dy + dz * dz) / 1.4)
        for me, other, sign in ((one, two, 1), (two, one, -1)):
            for axis, gap in enumerate((dx, dy, dz)):
                mean = (one[3 + axis] + two[3 + axis] * 0.8) / 1.8
                me[3 + axis] += dt * (
                    sign * gap * pull * other[6] - close * (me[3 + axis] - mean)
                )
        for core in (one, two):
            core[0] += core[3] * dt
            core[1] += core[4] * dt
            core[2] += core[5] * dt
        ax, ay, az, am = one[0], one[1], one[2], one[6] * dt
        bx, by, bz, bm = two[0], two[1], two[2], two[6] * dt
        for star in data["stars"]:
            x, y, z, u, v, w, _ = star
            p, q, r = ax - x, ay - y, az - z
            f = am * (p * p + q * q + r * r + 0.03) ** -1.5
            i, j, k = bx - x, by - y, bz - z
            g = bm * (i * i + j * j + k * k + 0.03) ** -1.5
            u += p * f + i * g
            v += q * f + j * g
            w += r * f + k * g
            star[0] = x + u * dt
            star[1] = y + v * dt
            star[2] = z + w * dt
            star[3], star[4], star[5] = u, v, w
        data["time"] += dt

    def paint(self, px, t):
        self.twinkle(px, t)
        data = self.data
        if self.still:
            while data["time"] < 5.6:
                self._step(0.05)
        elif self.clock is not None:
            step = max(0.0, min(0.5, t - self.clock)) * 0.11
            for _ in range(math.ceil(step / 0.03)):
                self._step(step / math.ceil(step / 0.03))
        self.clock = t
        fade = min(
            1.0, data["rise"] + data["time"], (self.LIFE * 0.11 - data["time"]) / 1.5
        )
        if fade <= 0:
            self._start(data)
            data["rise"] = fade = 0.0
        scale = min(self.w / 6.2, (self.h - self.top) / 3.7)
        one, two = data["cores"]
        mx = (one[0] + two[0] * 0.8) / 1.8
        my = (one[1] + two[1] * 0.8) / 1.8
        cx, cy = (
            self.w / 2 - mx * scale,
            self.top + (self.h - self.top) / 2 - my * scale,
        )
        w, h = self.w, self.h
        soft, hard = int(9 * fade), int((34 + 10 * self.mood.heat) * fade)
        for star in data["stars"]:
            x, y = int(cx + star[0] * scale), int(cy + star[1] * scale / self.k)
            if 1 <= x < w - 1 and 1 <= y < h - 1:
                i = y * w + x
                color = star[6]
                px[i] = mix(px[i], color, hard, 64)
                for j in (i - 1, i + 1, i - w, i + w):
                    px[j] = mix(px[j], color, soft, 64)
        for core, color in ((one, 0xFFE7BE), (two, 0xFFD0A0)):
            x, y = cx + core[0] * scale, cy + core[1] * scale / self.k
            self.light(px, x, y, max(4, round(scale * 0.55)), color, 0.75 * fade, 2.4)
            self.light(px, x, y, max(2.5, round(scale * 0.13)), 0xFFFFFF, 0.9 * fade)


class Pillars(Scene):
    """Towers of dust. Each success lights a new star."""

    seed = 16

    def build(self):
        w, h, top = self.w, self.h, self.top
        self.gradient((0x0C2B45, 0x1C5563, 0x4F7463, 0x8E7A4C))
        for y in range(h):
            for x in range(w):
                i = y * w + x
                v = cloud(x / 40, y / 26, 12)
                self.base[i] = mix(self.base[i], 0x081428, int((1 - v) * 44), 64)
                if v > 0.5 and self.opt["nebula"]:
                    self.base[i] = mix(self.base[i], 0xD8A860, int((v - 0.5) * 70), 64)
        self.scatter(130, colors=(0xFFF2D8, 0xDCEBFF, 0xFFC890))
        size = h - top
        # Center, height, width at the foot and lean, as shares of the picture.
        self.tips = []
        for n, (at, high, foot, lean) in enumerate(
            (
                (0.76, 0.5, 0.10, -0.05),
                (0.55, 0.7, 0.10, 0.03),
                (0.33, 0.93, 0.13, 0.05),
            )
        ):
            peak = top + size * (1 - high)
            foot = foot * min(w, size * 2.6)
            for y in range(max(0, int(peak)), h):
                down = (y - peak) / max(1, h - peak)
                mid = w * at + lean * w * (1 - down) + 5 * (noise(y / 9, n, 3) - 0.5)
                wide = foot * (0.22 + 0.5 * down + 0.5 * down**3)
                wide *= 0.72 + 0.6 * noise(y / 7, n * 5, 7)
                wide *= min(1, 0.35 + down * 9)
                for x in range(int(mid - wide * 1.3), int(mid + wide * 1.3) + 1):
                    if not 0 <= x < w:
                        continue
                    side = (x - mid) / wide
                    ragged = abs(side) + 0.55 * (cloud(x / 6, y / 6, 60 + n, 3) - 0.5)
                    if ragged > 1:
                        continue
                    depth = cloud(x / 9, y / 13, 80 + n)
                    color = mix(0x1A0D12, 0x7A4A2C, int(depth * 15))
                    # Light from hot stars above scrapes the left edge and the tip.
                    rim = max(0, ragged - 0.62) / 0.38 * (1.0 if side < 0 else 0.45)
                    rim = max(rim, 0.9 - down * 14)
                    color = mix(color, 0xF6C98A, int(min(1, rim) * 13))
                    self.base[y * w + x] = color
            self.tips.append((w * (at + lean), peak, foot))

    def _star(self, px, x, y, size, color, strength):
        self.light(px, x, y, max(1.5, size * 0.7), color, strength, 1.7)
        for n in range(1, int(size * 1.8) + 1):
            part = strength * 50 * (1 - n / (size * 1.8 + 1)) ** 1.5
            for dx, dy in ((n, 0), (-n, 0), (0, n), (0, -n)):
                self.dot(px, x + dx, y + dy, color, part)
        self.dot(px, x, y, 0xFFFFFF, 64 * min(1, strength * 1.3))

    def paint(self, px, t):
        self.twinkle(px, t)
        w, h = self.w, self.h
        span = h - self.top
        for n in range(7):
            x, y = w * chance(n, 11), self.top + span * 0.8 * chance(n, 12)
            level = 0.62 + 0.1 * math.sin(t * 0.5 + n)
            self._star(px, x, y, 2 + 3 * chance(n, 13), 0xFFE9C4, level)
        # Gas boils off the tips.
        for n in range(int(90 * self.amount)):
            x, y, foot = self.tips[n % 3]
            age = (t * (0.02 + 0.03 * RAND[n]) + RAND[n + 700]) % 1
            sway = math.sin(age * 5 + n) * 2
            self.dot(
                px,
                x + (RAND[n + 1400] - 0.5) * foot * (0.7 + age) + sway,
                y + 5 - age * span * 0.22,
                0xFFDFA8,
                26 * math.sin(age * math.pi),
            )
        # Young stars warm the dust from inside while the model works.
        warm = 0.25 + 0.55 * self.mood.heat
        for n, (x, y, foot) in enumerate(self.tips):
            beat = 0.75 + 0.25 * math.sin(t * 0.9 + n * 2)
            self.light(
                px, x, y + span * 0.09, max(3, round(foot * 0.7)), 0xFF7A3C, warm * beat
            )
        births = self.mood.births
        while len(births) < min(24, self.mood.wins):
            births.append(t)
        for n, born in enumerate(births):
            age = max(0.0, t - born) if not self.still else 9
            burst = 1 + 2.2 * math.exp(-age * 0.8)
            x = w * (0.08 + 0.84 * chance(n, 71))
            y = self.top + span * (0.06 + 0.6 * chance(n, 72))
            color = (0x9FD4FF, 0xFFD9A0, 0xFFB0C8)[n % 3]
            self._star(
                px, x, y, (2.5 + 2 * chance(n, 73)) * burst, color, min(1, age * 1.5)
            )
