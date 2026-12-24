"""Shared responsive wordmark for the picker, welcome screen and settings."""

LOGO = (
    "██████▄  ▄███▄  ████████  ▄█████ ██   ██ ██████▄   ▄███▄  ██     ██ ██▄  ██",
    "██   ██ ██▀ ▀██    ██    ██▀     ██   ██ ██   ▀██ ██▀ ▀██ ██  ▄  ██ ███▄ ██",
    "██████▀ ███████    ██    ██      ███████ ██    ██ ███████ ██ ███ ██ ██▀█▄██",
    "██      ██   ██    ██    ██▄     ██   ██ ██   ▄██ ██   ██ ███▀ ▀███ ██ ▀███",
    "██      ██   ██    ██     ▀█████ ██   ██ ██████▀  ██   ██ ██▀   ▀██ ██  ▀██",
)
SMALL_LOGO = (
    "█▀█ ▄▀▄ ▀█▀ █▀▀ █ █ █▀▄ ▄▀▄ █   █ █▄ █",
    "█▀▀ █▀█  █  █   █▀█ █ █ █▀█ █ █ █ █ ▀█",
    "▀   ▀ ▀  ▀  ▀▀▀ ▀ ▀ ▀▀  ▀ ▀ ▀▄▀▄▀ ▀  ▀",
)

# The original picker gradient maps exactly to ANSI 183, 147, 111, 117, 159.
PICKER = ("d7afff", "afafff", "87afff", "87d7ff", "afffff")
WELCOME = ("e17aff", "ce82ff", "c7a0ff", "dfc6ff", "fff3ff")
PALETTES = {
    "dawn": ("ff5f87", "ff875f", "ffaf5f", "ffd787", "ffffaf"),
    "aurora": ("8787ff", "5fafff", "00d7d7", "5fffd7", "afffaf"),
    "orchid": ("875fff", "af5fff", "ff5fd7", "ff87af", "ffd7df"),
    "glacier": ("5f87ff", "5fafff", "87d7ff", "afffff", "ffffff"),
    "forest": ("00af87", "5fd787", "afff87", "d7ffaf", "ffffd7"),
    "silver": ("878787", "afafaf", "d7d7d7", "eeeeee", "ffffff"),
}
GLYPHS = {
    "blocks": "█▄▀∞",
    "ascii": "#%*~",
    "dots": "⣿⣤⠛∞",
    "shade": "▓▒░∞",
}
VALUES = {
    "banner_size": ("auto", "small", "large", "line"),
    "banner_style": ("classic", *GLYPHS),
    "banner_palette": ("classic", *PALETTES),
    "banner_reverse": (False, True),
}
DEFAULTS = {key: choices[0] for key, choices in VALUES.items()}


def logo(width, height, size="auto", *, scene=False):
    """Keep space for the prompt, world card and session columns."""
    if scene:
        wide = width >= 114 and height >= 22
        large = width >= 144 and height >= 27
        if size == "large":
            large = width >= (144 if wide else len(LOGO[0]) + 2) and height >= 19
        small = width >= 50 and height >= 19
        line = ("P A T C H D A W N",)
    else:
        large = width >= len(LOGO[0]) and height >= (15 if size == "large" else 20)
        small = width >= len(SMALL_LOGO[0]) and height >= 13
        line = ("∞ PATCHDAWN",)
    if size == "line" or not small:
        return line
    return LOGO if large and size != "small" else SMALL_LOGO


def render(width, height, options, *, scene=False):
    rows = logo(width, height, options.get("banner_size", "auto"), scene=scene)
    style = options.get("banner_style", "classic")
    if options.get("ascii") or (style == "classic" and scene and rows is LOGO):
        style = "ascii"
    table = str.maketrans("█▄▀∞", GLYPHS.get(style, GLYPHS["blocks"]))
    palette = options.get("banner_palette", "classic")
    colors = PALETTES.get(palette, WELCOME if scene else PICKER)
    if options.get("banner_reverse"):
        colors = colors[::-1]
    # Preserve classic row colors. Spread new gradients over the whole logo.
    step = 2 if palette != "classic" and len(rows) == 3 else 1
    return tuple((row.translate(table), colors[i * step]) for i, row in enumerate(rows))
