"""Cells with their own glyph, ink and paper. Used by landscape worlds.

A cell packs into one integer: glyph index, 24-bit ink, 24-bit paper. TON 618
keeps its smaller indexed cells. Both share the buffers owned by Engine.
"""

from functools import lru_cache

# Lower eighths give silhouettes eight times the vertical detail of a cell.
BLOCKS = "▁▂▃▄▅▆▇█"
# Quarter blocks by covered corners: 1 top left, 2 top right, 4 and 8 below.
QUADS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"
SOLID = set(BLOCKS + QUADS[1:])
PLAIN = " .,:;*+-=~/\\|_^#%@'`\"ovOxwWMY()[]<>!$&{}iT"
GLYPHS = PLAIN + BLOCKS + "·•✦▒▘▝▀▖▌▞▛▗▚▐▜▙▟"
ASCII = PLAIN + "___==###" + "..+%" + "`'\",|/F.\\|7L/"
GLYPH = {c: i for i, c in enumerate(GLYPHS)}
RAMP = "  ..,,::;;--=~++**oo%%##@@"


# Bits 56 and 57 pick another table for the glyph byte: 1 is a Braille pattern,
# 2 a shade. Without color or Unicode each one falls back to its own density.
EXTRA = "".join(map(chr, range(0x2800, 0x2900))) + " ░▒▓█".ljust(256)
WEIGHT = "".join(" .,:;~*#@"[i.bit_count()] for i in range(256)) + " .:*#".ljust(256)


def pack(ink, paper, glyph=0):
    return glyph | ink << 8 | paper << 32


def rgb24(color):
    r, g, b = color
    return (
        (0 if r < 0 else 255 if r > 255 else int(r)) << 16
        | (0 if g < 0 else 255 if g > 255 else int(g)) << 8
        | (0 if b < 0 else 255 if b > 255 else int(b))
    )


def split(color):
    return color >> 16, color >> 8 & 255, color & 255


@lru_cache(maxsize=16384)
def mix(a, b, part, whole=16):
    """Blend two packed colors. Integer steps keep the cache small."""
    if part <= 0:
        return a
    if part >= whole:
        return b
    keep = whole - part
    return (
        ((a >> 16) * keep + (b >> 16) * part) // whole << 16
        | ((a >> 8 & 255) * keep + (b >> 8 & 255) * part) // whole << 8
        | ((a & 255) * keep + (b & 255) * part) // whole
    )


# Channel values are bytes. Resolve the six-level cube once, keeping the
# lower index on ties, including at the irregular black-to-red step.
_STEPS = (0, 95, 135, 175, 215, 255)
_CUBE = tuple(min(range(6), key=lambda i: abs(v - _STEPS[i])) for v in range(256))


@lru_cache(maxsize=8192)
def nearest(color):
    """Closest xterm color. Grays use their own finer ramp."""
    r, g, b = split(color)
    x, y, z = _CUBE[r], _CUBE[g], _CUBE[b]
    gray = max(0, min(23, round(((r + g + b) / 3 - 8) / 10)))
    level = 8 + gray * 10
    a, c, d = _STEPS[x], _STEPS[y], _STEPS[z]
    far = (a - r) ** 2 + (c - g) ** 2 + (d - b) ** 2
    if (level - r) ** 2 + (level - g) ** 2 + (level - b) ** 2 < far:
        return 232 + gray
    return 16 + x * 36 + y * 6 + z


@lru_cache(maxsize=8192)
def ink_code(color, mode):
    if mode == "truecolor":
        return f"\033[38;2;{color >> 16};{color >> 8 & 255};{color & 255}m"
    return f"\033[38;5;{nearest(color)}m"


@lru_cache(maxsize=8192)
def paper_code(color, mode):
    if mode == "truecolor":
        return f"\033[48;2;{color >> 16};{color >> 8 & 255};{color & 255}m"
    return f"\033[48;5;{nearest(color)}m"


@lru_cache(maxsize=16384)
def flat(cell, mode, ascii_only):
    """Without paper colors, tone comes from the density of the glyph itself."""
    from continuum_code.worlds.engine.singularity import ink

    glyph = cell & 255
    extra = cell >> 56
    fore, paper = split(cell >> 8 & 0xFFFFFF), split(cell >> 32 & 0xFFFFFF)
    if extra:
        char = WEIGHT[glyph + (extra - 1) * 256]
        lift = max(1, 170 / max(1, *fore))
        return ink(tuple(min(255, int(v * lift)) for v in fore), mode), char
    char = (ASCII if ascii_only else GLYPHS)[glyph]
    light = [(3 * r + 6 * g + b) / 2550 for r, g, b in (fore, paper)]
    partial = char in SOLID
    if glyph == 0 or partial or abs(light[0] - light[1]) < 0.12:
        # A solid shape would read as white, whatever its real tone is.
        tone = sum(light) / 2 if partial else light[1]
        char = RAMP[min(len(RAMP) - 1, int(tone * 0.97 * len(RAMP)))]
        fore = paper if glyph == 0 else fore
    peak = max(1, *fore)
    # Sixteen colors cannot carry shade, so keep the hue and lift the value.
    vivid = tuple(min(255, int(v * max(1, 170 / peak))) for v in fore)
    return ink(vivid, mode), char


@lru_cache(maxsize=16384)
def _appearance(cell, mode, ascii_only):
    """Project a packed cell to exactly the colors and glyph the TTY sees."""
    if mode not in ("256", "truecolor"):
        code, char = flat(cell, mode, ascii_only)
        return None, code, char
    glyph = cell & 255
    extra = cell >> 56
    if extra:
        char = (WEIGHT if ascii_only else EXTRA)[glyph + (extra - 1) * 256]
    else:
        char = (ASCII if ascii_only else GLYPHS)[glyph]
    paper = paper_code(cell >> 32 & 0xFFFFFF, mode)
    ink = ink_code(cell >> 8 & 0xFFFFFF, mode) if char != " " else None
    return paper, ink, char


def encode(front, back, width, top, left, mode, ascii_only):
    """Emit only changed cells, sharing cursor moves and color changes."""
    chunks = []
    add = chunks.append
    ink = paper = None
    cursor = -2
    for start in range(0, len(back), width):
        row = back[start : start + width]
        before = front[start : start + width]
        if row == before:
            continue
        for n, cell in enumerate(row, start):
            old = before[n - start]
            if cell == old or cell < 0:
                continue
            # Palette fades can change thousands of RGB values with no
            # visible change at the terminal's actual color depth.
            visible = _appearance(cell, mode, ascii_only)
            if old >= 0 and visible == _appearance(old, mode, ascii_only):
                continue
            shade, code, char = visible
            if cursor != n or n == start:
                add(f"\033[{top + n // width};{left + n % width}H")
            cursor = n + 1
            if shade != paper:
                paper = shade
                add(shade)
            if code is not None and code != ink:
                ink = code
                add(code)
            add(char)
    return chunks


# Reserve a bounded subset of the one-byte glyph table for subcell star groups.
# Every Braille glyph has a density-matched fallback for ASCII terminals.
DOT_START = len(GLYPHS)
DOT_MASKS = tuple(i for i in range(1, 256) if i.bit_count() <= 3 or i.bit_count() >= 6)
GLYPHS += "".join(chr(0x2800 + i) for i in DOT_MASKS)
ASCII += "".join(" .,:;~*#@"[i.bit_count()] for i in DOT_MASKS)
GLYPH.update({char: i for i, char in enumerate(GLYPHS[DOT_START:], DOT_START)})
