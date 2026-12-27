"""Names, facts and options of the gallery worlds."""

from continuum_code.worlds.gallery import horizons, nature, originals, places, space

# name: scene, description in the menu, facts in the welcome card
_ENTRIES = {
    "Incursion": (
        space.Incursion,
        "Two Earths drift together and break against each other.",
        ("Two Earths, one sky", "A full collision: ~3 minutes", "Then it begins again"),
    ),
    "Saturn": (
        space.Saturn,
        "The ringed giant with orbiting grains and three moons.",
        ("Type: Gas giant", "Diameter: ~120,500 km", "Day: ~10.7 hours"),
    ),
    "Pulsar": (
        space.Pulsar,
        "A dead star that sweeps the sky with two beams.",
        ("Type: Neutron star", "Diameter: ~20 km", "Beams slowed for the eye"),
    ),
    "Galaxy Collision": (
        space.Collision,
        "Two spirals pull each other apart. It never stops changing.",
        ("Two spirals merge", "Simulated gravity", "In nature: ~1 billion years"),
    ),
    "Pillars of Creation": (
        space.Pillars,
        "Towers of dust. Each finished task lights a new star.",
        ("Eagle Nebula, M16", "Distance: ~6,500 light-years", "Success lights a star"),
    ),
    "Aurora": (
        nature.Aurora,
        "Northern lights over snowy mountains and a quiet lake.",
        ("Northern lights", "Height: ~100-300 km", "Brighter while working"),
    ),
    "Deep Ocean": (
        nature.Ocean,
        "Jellyfish, schools of fish and a whale that comes by.",
        ("Glowing jellyfish", "Light follows the real hour", "Watch for the whale"),
    ),
    "Firefly Forest": (
        nature.Fireflies,
        "A misty summer night. Fireflies glow in step during work.",
        ("Summer night", "Mist, moon and old trees", "They glow in step at work"),
    ),
    "Neon City": (
        places.City,
        "Rain, signs and flying cars above a wet street.",
        ("Rain all night", "Flying traffic", "Windows wake with activity"),
    ),
    "Retro Sunset": (
        places.Sunset,
        "A striped sun and an endless glowing grid.",
        ("Est. 1984", "Endless road", "Faster while working"),
    ),
    "Japanese Garden": (
        places.Garden,
        "A pagoda, a bridge and koi. Follows the hour and the season.",
        ("Pagoda, bridge and koi", "Follows the real hour", "Four seasons"),
    ),
    "Night Train": (
        places.Train,
        "A window seat past towns, forests, the sea and tunnels.",
        ("Window seat", "Next stop: unknown", "Tea included"),
    ),
    "Code Rain": (
        originals.CodeRain,
        "Falling symbols that draw a figure after each finished task.",
        (
            "Falling symbols",
            "Success draws a figure",
        ),
    ),
    "Living Network": (
        originals.Network,
        "Nerve cells that show when the model reads, writes or tests.",
        ("Blue: reading", "Green: writing", "Gold: running tests"),
    ),
    "Floating Islands": (
        originals.Islands,
        "A castle in the sky, waterfalls and distant dragons.",
        ("Castle in the sky", "Dragons in the distance", "Follows the real hour"),
    ),
    "Pixel Aquarium": (
        originals.Aquarium,
        "Large pixels and calm fish. The lightest animated world.",
        ("Large pixels, small cost", "Success feeds the fish"),
    ),
}
HORIZONS = {
    "Supernova": (
        horizons.Supernova,
        "A stellar shell expands into glowing filaments.",
        ("HORIZONS", "Supernova"),
    ),
    "Binary Black Hole": (
        horizons.Binary,
        "Two luminous disks spiral together.",
        ("HORIZONS", "Binary Black Hole"),
    ),
    "Solar Storm": (
        horizons.Storm,
        "Plasma arches above solar granules.",
        ("HORIZONS", "Solar Storm"),
    ),
    "Wormhole": (
        horizons.Tunnel,
        "A curved tunnel of receding rings.",
        ("HORIZONS", "Wormhole"),
    ),
    "Eclipse": (
        horizons.Eclipse,
        "The Moon crosses a golden corona.",
        ("HORIZONS", "Eclipse"),
    ),
    "Alien Planet": (
        horizons.Alien,
        "Two moons above a glowing valley.",
        ("HORIZONS", "Alien Planet"),
    ),
    "Cyberpunk Tokyo": (
        horizons.Tokyo,
        "Trains and neon behind a curtain of rain.",
        ("HORIZONS", "Cyberpunk Tokyo"),
    ),
    "Sakura": (
        horizons.Sakura,
        "Wind carries blossoms across the valley.",
        ("HORIZONS", "Sakura"),
    ),
    "Volcano": (
        horizons.Volcano,
        "Molten rocks follow ballistic arcs.",
        ("HORIZONS", "Volcano"),
    ),
    "Ancient Ruins": (
        horizons.Ruins,
        "Vines and mist surround an ancient temple.",
        ("HORIZONS", "Ancient Ruins"),
    ),
    "Space Station": (
        horizons.Station,
        "Solar wings over the curved Earth.",
        ("HORIZONS", "Space Station"),
    ),
    "Quantum Core": (
        horizons.Core,
        "Six orbits react to model activity.",
        ("HORIZONS", "Quantum Core"),
    ),
}
_ENTRIES.update(HORIZONS)
WORLDS = {name: entry[0] for name, entry in _ENTRIES.items()}
ROWS = tuple(("world:" + name, name, entry[1]) for name, entry in _ENTRIES.items())
CARDS = {name: (name.upper(), entry[2]) for name, entry in _ENTRIES.items()}
DEFAULTS = {"scene_time": "real", "scene_season": "real"}
VALUES = {
    "scene_time": ("real", "dawn", "day", "sunset", "night"),
    "scene_season": ("real", "spring", "summer", "autumn", "winter"),
}


VISUAL = {
    "rotation": 0,
    "weather": "auto",
    "color_mix": 0,
    "red": 102,
    "green": 170,
    "blue": 255,
    "cinematic": True,
    "monitor": True,
}
DEFAULTS.update(VISUAL)
VALUES.update(
    {
        "rotation": (0, 30, 60, 180, 300, 900),
        "weather": ("auto", "clear", "rain", "snow"),
        "color_mix": (0, 8, 16, 24, 32),
        **{c: tuple(range(0, 256, 17)) for c in ("red", "green", "blue")},
    }
)


def used(values):
    return values.get("theme") in WORLDS or any(k in DEFAULTS for k in values)
