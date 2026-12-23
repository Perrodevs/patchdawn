"""Versioned presentation and workflow limits. No grants or credentials."""

import hashlib
import json
import os
import stat
import tempfile
import time

import milky_way
from singularity import DEFAULTS, PALETTES, THEMES, WINTER
from storage import home
from winter_light import WEATHER

VERSION = 6
LIMITS = {"model_calls", "model_seconds", "client_mb", "output_cap", "workers"}
BASE = {
    **DEFAULTS,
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
    **milky_way.VALUES,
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
    if data["version"] not in (1, 2, 3, 4, 5, VERSION):
        raise Unsupported("Unsupported preferences version. File preserved.")
    if set(data) != {"version", "values"}:
        raise ValueError("Unrecognized preferences fields.")
    values = data["values"]
    if data["version"] == 1 and isinstance(values, dict) and "animations" in values:
        values["motion"] = values.pop("animations")
    return check(values)


def version(values):
    """Oldest format that can hold these values, so older clients keep working."""
    if values.get("theme") == milky_way.MILKY or any(
        k.startswith("mw_") for k in values
    ):
        return VERSION
    if values.get("theme") == WINTER or any(k.startswith("winter_") for k in values):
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
                    values = read(path)
                except FileNotFoundError:
                    values = {}
                except (Unsupported, OSError) as exc:
                    self.blocked.add(scope)
                    self.notice = f"{scope} preferences unavailable. {exc}"
                    values = {}
                except ValueError:
                    os.replace(path, path.with_suffix(f".corrupt-{time.time_ns()}"))
                    self.notice = f"Recovered {scope} settings. Invalid file preserved in private storage."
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
                latest = read(path)
            except FileNotFoundError:
                latest = {}
            if replace and latest != self.layers[self.scope]:
                raise ValueError(
                    "Settings changed in another session. Reopen before replacing."
                )
            new = changes if replace else latest | changes
            write(path, new)
            self.layers[self.scope] = new

    def export(self):
        write(self.export_file, self.options)

    def import_file(self):
        self.update(read(self.export_file), replace=True)
