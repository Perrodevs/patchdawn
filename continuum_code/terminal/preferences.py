"""Versioned presentation and workflow limits. No grants or credentials."""

import hashlib
import json
import os
import stat
import tempfile
import time

from continuum_code.memory.session_schema import home, location
from continuum_code.terminal import accessibility, banner
from continuum_code.terminal.language import said, t
from continuum_code.worlds.engine.singularity import (
    DEFAULTS,
    PALETTES,
    THEMES,
    WINTER,
    WR124,
)
from continuum_code.worlds.gallery import catalog
from continuum_code.worlds.milky_way import milky_way
from continuum_code.worlds.winter.winter_light import WEATHER

VERSION = 10
LIMITS = {"model_calls", "model_seconds", "client_mb", "output_cap", "workers"}
BASE = {
    **DEFAULTS,
    **banner.DEFAULTS,
    **accessibility.DEFAULTS,
    "startup": "ask",
    "restore": False,
    "shortcut": True,
    "attempts": 3,
    "model_calls": 20,
    "output_cap": 8192,
    "model_seconds": 0,
    "client_mb": 0,
    "workers": "auto",
}
VALUES = {
    **banner.VALUES,
    **accessibility.VALUES,
    **milky_way.VALUES,
    **catalog.VALUES,
    "theme": (*THEMES, "Original"),
    "palette": tuple(PALETTES),
    "speed": (0.25, 0.5, 1.0, 1.5, 2.0),
    "intensity": (0.6, 0.8, 1.0, 1.2, 1.4),
    "particles": (0, 12, 28, 48, 80),
    "chat_intensity": (0.15, 0.3, 0.45, 0.6, 0.8, 1.0),
    "scale": (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
    "transition": (0.0, 0.3, 0.6, 0.9, 1.2),
    "color": ("auto", "truecolor", "256", "16", "mono"),
    "quality": ("high", "standard"),
    "fps": (5, 10, 15, 20, 24, 30),
    "startup": ("ask", "isolated", "plan"),
    "attempts": (1, 2, 3),
    "model_calls": (1, 2, 4, 8, 12, 20, 32),
    "output_cap": (512, 1024, 2048, 4096, 8192),
    "model_seconds": (0, 30, 60, 120, 300, 600),
    "workers": ("auto", "single"),
    "client_mb": (0, 64, 128, 256, 512),
    "winter_time": ("real", "accelerated", "fixed"),
    "winter_hour": tuple(range(24)),
    "winter_cycle": (1, 2, 5, 10, 20, 30, 60),
    "winter_weather": tuple(WEATHER),
    "winter_snow": (0.0, 0.5, 1.0, 1.5, 2.0),
    "winter_snow_speed": (0.5, 0.75, 1.0, 1.5, 2.0),
    "winter_wind": (0.0, 0.5, 1.0, 1.5, 2.0),
    "winter_clouds": (0.0, 0.5, 1.0, 1.5, 2.0),
    "wr124_quality": ("minimal", "balanced", "cinematic", "ultra"),
    "wr124_camera": ("static", "orbit", "drift", "deep", "manual"),
    "wr124_camera_speed": (0.25, 0.5, 1.0, 2.0, 4.0),
    "wr124_x": (-1.0, -0.5, 0.0, 0.5, 1.0),
    "wr124_y": (-1.0, -0.5, 0.0, 0.5, 1.0),
    "wr124_tilt": (-45, -30, -15, 0, 15, 30, 45),
    "wr124_scale": (0.6, 0.8, 1.0, 1.2, 1.5),
    "wr124_density": (0.5, 0.75, 1.0, 1.25, 1.5),
    "wr124_filaments": (0.0, 0.5, 1.0, 1.4),
    "wr124_core": (0.4, 0.7, 1.0, 1.3, 1.6),
    "wr124_wind": (0.0, 0.5, 1.0, 1.5, 2.0),
    "wr124_wind_speed": (0.25, 0.5, 1.0, 1.5, 2.0),
    "wr124_turbulence": (0.0, 0.5, 1.0, 1.5, 2.0),
    "wr124_dust": (0.0, 0.5, 1.0, 1.5),
    "wr124_stars": (0.0, 0.5, 1.0, 1.5, 2.0),
    "wr124_diffraction": (0.0, 0.5, 1.0, 1.5),
    "wr124_saturation": (0.0, 0.5, 0.75, 1.0, 1.25),
    "wr124_seed": tuple(range(1, 25)),
    "wr124_glyphs": ("braille", "blocks", "text", "ascii"),
}
for name, default in BASE.items():
    if type(default) is bool:
        VALUES[name] = (False, True)


class Unsupported(ValueError):
    pass


def check(values):
    if not isinstance(values, dict) or any(
        k not in BASE or type(v) is not type(BASE[k]) or v not in VALUES[k]
        for k, v in values.items()
    ):
        raise ValueError(
            "Invalid setting or value. Only listed preferences are accepted."
        )
    return values


def read(path):
    # Never follow a user-supplied link or read a device, FIFO or oversized file.
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size > 8192
        or info.st_uid != os.getuid()
    ):
        raise Unsupported(
            "Unsafe preferences file. Check the private settings directory."
        )
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as f:
        try:
            data = json.loads(f.read(8193))
        except RecursionError as exc:
            raise ValueError("Settings nesting is too deep.") from exc
    if not isinstance(data, dict) or type(data.get("version")) is not int:
        raise ValueError("Invalid preferences document.")
    if data["version"] not in range(1, VERSION + 1):
        raise Unsupported("Unsupported preferences version. File preserved.")
    if set(data) != {"version", "values"}:
        raise ValueError("Unrecognized preferences fields.")
    values = data["values"]
    if data["version"] == 1 and isinstance(values, dict) and "animations" in values:
        values["motion"] = values.pop("animations")
    return check(values)


def global_options():
    """The project is unknown at the picker. Leave recovery to Preferences."""
    try:
        if not location().exists():
            return BASE.copy()
        return BASE | read_layer(home() / "settings.json")
    except (OSError, ValueError, RecursionError):
        return BASE


def version(values):
    """Oldest format that can hold these values, so older clients keep working."""
    theme = values.get("theme")
    if accessibility.VALUES.keys() & values.keys():
        return VERSION
    if banner.VALUES.keys() & values.keys():
        return 9
    if catalog.used(values):
        return 8
    if theme == WR124 or any(k.startswith("wr124_") for k in values):
        return 7
    if theme == milky_way.MILKY or any(k.startswith("mw_") for k in values):
        return 6
    if theme == WINTER or any(k.startswith("winter_") for k in values):
        return 5
    if "workers" in values:
        return 4
    return 3 if LIMITS.intersection(values) else 2


def write(path, values):
    payload = json.dumps(
        {
            "version": version(values),
            "values": check(values),
        },
        indent=2,
        sort_keys=True,
    )
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        temp = os.path.join(tmp, "settings.json")
        with os.fdopen(
            os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
        ) as f:
            f.write(payload + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)


def extension(key, value):
    return key in catalog.VISUAL or (key == "theme" and value in catalog.HORIZONS)


def read_layer(path):
    """Keep new visual keys out of the contract used by earlier clients."""
    values = read(path)
    try:
        visuals = read(path.with_name("horizons-" + path.name))
    except FileNotFoundError:
        return values
    except ValueError as exc:
        # A broken extension must never quarantine a valid base document.
        raise Unsupported("Invalid preferences document.") from exc
    if any(not extension(k, v) for k, v in visuals.items()):
        raise Unsupported("Unrecognized preferences fields.")
    # An older client may have picked a different theme since our last save.
    return visuals | values


def write_layer(path, values):
    visuals = {k: v for k, v in values.items() if extension(k, v)}
    side = path.with_name("horizons-" + path.name)
    if visuals or os.path.lexists(side):
        write(side, visuals)
    write(path, {k: v for k, v in values.items() if k not in visuals})


class Preferences:
    def __init__(self, store):
        self.store = store
        root = home()
        tag = hashlib.sha256(store.key.encode()).hexdigest()
        self.paths = {
            "global": root / "settings.json",
            "project": root / f"settings-{tag}.json",
        }
        self.export_file = root / "settings-export.json"
        self.scope = "global"
        self.layers = {}
        self.blocked = set()
        self.notice = ""
        with store.exclusive():
            for scope, path in self.paths.items():
                try:
                    values = read_layer(path)
                except FileNotFoundError:
                    values = {}
                except (Unsupported, OSError) as exc:
                    self.blocked.add(scope)
                    self.notice = t(
                        "{scope} preferences unavailable. {exc}",
                        scope=scope,
                        exc=said(exc),
                    )
                    values = {}
                except ValueError:
                    os.replace(path, path.with_suffix(f".corrupt-{time.time_ns()}"))
                    self.notice = t(
                        "Recovered {scope} settings. Invalid file preserved in private storage.",
                        scope=scope,
                    )
                    values = {}
                self.layers[scope] = values
        if self.layers["project"]:
            self.scope = "project"
        if self.notice:
            print("  " + self.notice)

    @property
    def options(self):
        return BASE | self.layers["global"] | self.layers["project"]

    def current(self, name):
        if self.scope == "global":
            return self.layers["global"].get(name, BASE[name])
        return self.options[name]

    def update(self, changes, *, replace=False):
        check(changes)
        path = self.paths[self.scope]
        if self.scope in self.blocked:
            raise ValueError("Preferences unavailable. Existing file preserved.")
        with self.store.exclusive():
            try:
                latest = read_layer(path)
            except FileNotFoundError:
                latest = {}
            if replace and latest != self.layers[self.scope]:
                raise ValueError(
                    "Settings changed in another session. Reopen before replacing."
                )
            new = changes if replace else latest | changes
            write_layer(path, new)
            self.layers[self.scope] = new

    def export(self):
        write(self.export_file, self.options)

    def import_file(self):
        self.update(read(self.export_file), replace=True)
