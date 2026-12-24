"""Build the two generated assets of the guide in docs/.

python3 -B -m tools.guide_assets font     draws docs/site/fonts/patchdawn-blocks.ttf
python3 -B -m tools.guide_assets worlds   records docs/site/worlds/*.js

The font extends the letters of the PatchDawn banner to a whole alphabet. The
worlds are frames drawn by the real engine. Standard library only.
"""

import json
import re
import struct
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs/site"

# Same notation as continuum_code/terminal/banner.py. Each row is two pixels.
GLYPHS = {
    "A": (" ▄███▄ ", "██▀ ▀██", "███████", "██   ██", "██   ██"),
    "B": ("██████▄", "██   ██", "██████ ", "██   ██", "██████▀"),
    "C": (" ▄█████", "██▀    ", "██     ", "██▄    ", " ▀█████"),
    "D": ("██████▄ ", "██   ▀██", "██    ██", "██   ▄██", "██████▀ "),
    "E": ("███████", "██     ", "██████ ", "██     ", "███████"),
    "F": ("███████", "██     ", "██████ ", "██     ", "██     "),
    "G": (" ▄█████ ", "██▀     ", "██  ████", "██▄   ██", " ▀█████▀"),
    "H": ("██   ██", "██   ██", "███████", "██   ██", "██   ██"),
    "I": ("██", "██", "██", "██", "██"),
    "J": ("     ██", "     ██", "     ██", "██▄ ▄██", " ▀███▀ "),
    "K": ("██  ▄██", "██▄██▀ ", "████   ", "██▀██▄ ", "██  ▀██"),
    "L": ("██     ", "██     ", "██     ", "██     ", "███████"),
    "M": ("██▄   ▄██", "███▄ ▄███", "██▀███▀██", "██ ▀█▀ ██", "██     ██"),
    "N": ("██▄  ██", "███▄ ██", "██▀█▄██", "██ ▀███", "██  ▀██"),
    "O": (" ▄████▄ ", "██▀  ▀██", "██    ██", "██▄  ▄██", " ▀████▀ "),
    "P": ("██████▄", "██   ██", "██████▀", "██     ", "██     "),
    "Q": (" ▄████▄ ", "██▀  ▀██", "██    ██", "██▄ ▀███", " ▀███▀██"),
    "R": ("██████▄", "██   ██", "██████▀", "██ ▀██▄", "██   ██"),
    "S": (" ▄█████", "██▀    ", " ▀███▄ ", "    ▀██", "█████▀ "),
    "T": ("████████", "   ██   ", "   ██   ", "   ██   ", "   ██   "),
    "U": ("██   ██", "██   ██", "██   ██", "██   ██", "▀█████▀"),
    "V": ("██    ██", "██    ██", "▀██  ██▀", " ▀████▀ ", "   ██   "),
    "W": ("██     ██", "██  ▄  ██", "██ ███ ██", "███▀ ▀███", "██▀   ▀██"),
    "X": ("██▄  ▄██", " ▀█▄▄█▀ ", "   ██   ", " ▄█▀▀█▄ ", "██▀  ▀██"),
    "Y": ("██▄  ▄██", " ▀█▄▄█▀ ", "   ██   ", "   ██   ", "   ██   "),
    "Z": ("███████", "   ▄██▀", " ▄██▀  ", "██▀    ", "███████"),
    "0": (" ▄███▄ ", "██▀ ▀██", "██ █ ██", "██▄ ▄██", " ▀███▀ "),
    "1": (" ▄██", "████", "  ██", "  ██", "  ██"),
    "2": ("█████▄ ", "    ▀██", " ▄███▀ ", "██▀    ", "███████"),
    "3": ("██████▄", "     ██", "  ████ ", "     ██", "██████▀"),
    "4": ("██   ██", "██   ██", "▀██████", "     ██", "     ██"),
    "5": ("███████", "██     ", "██████▄", "     ██", "██████▀"),
    "6": (" ▄████ ", "██▀    ", "██████▄", "██   ██", " ▀███▀ "),
    "7": ("███████", "    ▄██", "   ▄██▀", "  ▄██▀ ", "  ██▀  "),
    "8": (" ▄███▄ ", "██   ██", " ▀███▀ ", "██▀ ▀██", " ▀███▀ "),
    "9": (" ▄███▄ ", "██   ██", "▀██████", "    ▄██", " ████▀ "),
    ".": ("  ", "  ", "  ", "  ", "██"),
    ",": ("  ", "  ", "  ", "  ", "██", "▄█"),
    ":": ("  ", "██", "  ", "  ", "██"),
    ";": ("  ", "██", "  ", "  ", "██", "▄█"),
    "!": ("██", "██", "██", "  ", "██"),
    "¡": ("██", "  ", "██", "██", "██"),
    "?": ("█████▄ ", "    ▀██", "  ▄██▀ ", "       ", "  ██   "),
    "¿": ("   ██  ", "       ", " ▄██▀  ", "██▄    ", " ▀█████"),
    "-": ("     ", "     ", "█████", "     ", "     "),
    "+": ("      ", "  ██  ", "██████", "  ██  ", "      "),
    "/": ("     ██", "    ██▀", "  ▄██  ", " ██▀   ", "██     "),
    "·": ("  ", "  ", "██", "  ", "  "),
    "&": (" ▄██▄  ", " ██ █  ", " ▄██▀ █", "██ ▀██▀", "▀███▀██"),
    "'": ("██", "▀█", "  ", "  ", "  "),
    "(": (" ▄█", "██▀", "██ ", "██▄", " ▀█"),
    ")": ("█▄ ", "▀██", " ██", "▄██", "█▀ "),
    "∞": (
        "              ",
        " ▄███▄  ▄███▄ ",
        "██  ▀████▀  ██",
        "▀██▄██▀▀██▄██▀",
        "  ▀▀▀    ▀▀▀  ",
    ),
}
ACCENTS = {
    "Á": ("A", "acute"),
    "É": ("E", "acute"),
    "Í": ("I", "acute"),
    "Ó": ("O", "acute"),
    "Ú": ("U", "acute"),
    "Ü": ("U", "dots"),
    "Ñ": ("N", "tilde"),
}
UPM, PIXEL, GAP = 1000, 70, 1


def pixels(name):
    """Return the filled squares of a glyph as (column, row above baseline)."""
    if name in ACCENTS:
        base, mark = ACCENTS[name]
        cells, width = pixels(base)
        middle = width // 2
        marks = {
            "acute": [(0, 11), (1, 11), (1, 12), (2, 12)],
            "dots": [(-2, 11), (-1, 11), (1, 11), (2, 11)],
            "tilde": [(-3, 11), (-2, 12), (-1, 12), (0, 11), (1, 11), (2, 12)],
        }
        return cells | {(middle + x, y) for x, y in marks[mark]}, width
    cells = set()
    for index, row in enumerate(GLYPHS[name]):
        top = 9 - index * 2
        for column, char in enumerate(row):
            if char in "█▀":
                cells.add((column, top))
            if char in "█▄":
                cells.add((column, top - 1))
    return cells, max(map(len, GLYPHS[name]))


def contours(cells):
    """Trace the edges around the filled squares. Outer loops run clockwise."""
    edges = {}
    for x, y in cells:
        for (dx, dy), start, end in (
            ((-1, 0), (x, y), (x, y + 1)),
            ((0, 1), (x, y + 1), (x + 1, y + 1)),
            ((1, 0), (x + 1, y + 1), (x + 1, y)),
            ((0, -1), (x + 1, y), (x, y)),
        ):
            if (x + dx, y + dy) not in cells:
                edges.setdefault(start, []).append(end)
    loops = []
    while edges:
        first = here = min(edges)
        loop, heading = [], None
        while True:
            ends = edges[here]
            # At a corner shared by two squares keep turning right.
            if len(ends) > 1 and heading:
                ends.sort(
                    key=lambda e: (
                        heading[0] * (e[1] - here[1]) - heading[1] * (e[0] - here[0])
                    )
                )
            after = ends.pop(0)
            if not ends:
                del edges[here]
            step = after[0] - here[0], after[1] - here[1]
            if step != heading:
                loop.append(here)
            heading, here = step, after
            if here == first:
                break
        if len(loop) > 2:
            (ax, ay), (bx, by), (cx, cy) = loop[-1], loop[0], loop[1]
            if (bx - ax) * (cy - by) == (by - ay) * (cx - bx):
                loop.pop(0)
        loops.append(loop)
    return loops


def outline(name):
    cells, width = pixels(name)
    loops = [[(x * PIXEL, y * PIXEL) for x, y in loop] for loop in contours(cells)]
    points = [p for loop in loops for p in loop]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    data = struct.pack(">hhhhh", len(loops), min(xs), min(ys), max(xs), max(ys))
    last = -1
    for loop in loops:
        last += len(loop)
        data += struct.pack(">H", last)
    data += struct.pack(">H", 0) + b"\x01" * len(points)
    for axis in (0, 1):
        before = 0
        for point in points:
            data += struct.pack(">h", point[axis] - before)
            before = point[axis]
    data += b"\0" * (-len(data) % 4)
    return data, (width + GAP) * PIXEL, len(points), len(loops)


def font():
    names = [*GLYPHS, *ACCENTS]
    glyf, loca, metrics, codes = b"", [0], [(6 * PIXEL, 0)], {32: 1}
    metrics.append((4 * PIXEL, 0))
    loca += [0, 0]
    most_points = most_loops = widest = 0
    for number, name in enumerate(names, 2):
        data, advance, count, loops = outline(name)
        glyf += data
        loca.append(len(glyf))
        metrics.append((advance, struct.unpack(">h", data[2:4])[0]))
        for char in {name, name.lower()}:
            if len(char) == 1:
                codes[ord(char)] = number
        most_points, most_loops = max(most_points, count), max(most_loops, loops)
        widest = max(widest, advance)
    total = len(metrics)
    items = sorted(codes.items())
    count = len(items) + 1
    ends = [c for c, _ in items] + [0xFFFF]
    deltas = [(g - c) & 0xFFFF for c, g in items] + [1]
    power = 1
    while power * 2 <= count:
        power *= 2
    sub = struct.pack(
        ">HHHHHHH",
        4,
        16 + count * 8,
        0,
        count * 2,
        power * 2,
        power.bit_length() - 1,
        (count - power) * 2,
    )
    sub += struct.pack(f">{count}H", *ends) + b"\0\0"
    sub += struct.pack(f">{count}H", *ends) + struct.pack(f">{count}H", *deltas)
    sub += b"\0" * (count * 2)
    cmap = struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub
    labels = {
        0: "PatchDawn banner lettering. MIT License.",
        1: "PatchDawn Blocks",
        2: "Regular",
        3: "PatchDawn Blocks 1",
        4: "PatchDawn Blocks",
        5: "Version 1.0",
        6: "PatchDawnBlocks-Regular",
    }
    records, text = b"", b""
    for key, value in labels.items():
        raw = value.encode("utf-16-be")
        records += struct.pack(">HHHHHH", 3, 1, 0x409, key, len(raw), len(text))
        text += raw
    naming = struct.pack(">HHH", 0, len(labels), 6 + len(records)) + records + text
    ascent, descent = 930, -140
    os2 = struct.pack(">HhHHH", 4, 500, 700, 5, 0)
    os2 += struct.pack(">10h", 650, 600, 0, 75, 650, 600, 0, 350, 50, 300)
    os2 += struct.pack(">h", 0) + b"\0" * 10 + struct.pack(">4I", 3, 0, 0, 0)
    os2 += b"PDWN" + struct.pack(">HHH", 0x40, min(codes), 0xFFFF)
    os2 += struct.pack(">hhhHH", ascent, descent, 0, ascent, -descent)
    os2 += struct.pack(">II", 1, 0) + struct.pack(">hhHHH", 700, 700, 0, 32, 1)
    tables = {
        b"OS/2": os2,
        b"cmap": cmap,
        b"glyf": glyf,
        b"head": struct.pack(
            ">IIIIHHqqhhhhHHhhh",
            0x10000,
            0x10000,
            0,
            0x5F0F3CF5,
            0b1011,
            UPM,
            3849379200,
            3849379200,
            0,
            descent,
            widest,
            ascent,
            0,
            8,
            2,
            1,
            0,
        ),
        b"hhea": struct.pack(
            ">IhhhHhhhhhhhhhhhH",
            0x10000,
            ascent,
            descent,
            0,
            widest,
            0,
            0,
            widest,
            1,
            *[0] * 7,
            total,
        ),
        b"hmtx": b"".join(struct.pack(">Hh", *m) for m in metrics),
        b"loca": struct.pack(f">{len(loca)}I", *loca),
        b"maxp": struct.pack(
            ">IHHHHHHHHHHHHHH",
            0x10000,
            total,
            most_points,
            most_loops,
            0,
            0,
            1,
            *[0] * 8,
        ),
        b"name": naming,
        b"post": struct.pack(">IIhhIIIII", 0x30000, 0, -100, 50, 0, 0, 0, 0, 0),
    }

    def checksum(data):
        data += b"\0" * (-len(data) % 4)
        return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF

    size = len(tables)
    power = 8
    head = struct.pack(">IHHHH", 0x10000, size, power * 16, 3, (size - power) * 16)
    offset, directory, body = 12 + size * 16, b"", b""
    for tag, data in sorted(tables.items()):
        directory += struct.pack(">4sIII", tag, checksum(data), offset, len(data))
        padded = data + b"\0" * (-len(data) % 4)
        if tag == b"head":
            fix = offset + 8
        body += padded
        offset += len(padded)
    whole = bytearray(head + directory + body)
    adjust = (0xB1B0AFBA - checksum(bytes(whole))) & 0xFFFFFFFF
    whole[fix : fix + 4] = struct.pack(">I", adjust)
    path = OUT / "fonts/patchdawn-blocks.ttf"
    path.write_bytes(whole)
    print(path.name, len(whole), "bytes,", total, "glyphs")


ESCAPE = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])")
KEYS = "".join(chr(c) for c in range(35, 127) if chr(c) not in "\\`$'\"")


def read_cells(output, width, height):
    """Turn terminal output into one (character, ink, paper) per cell."""
    grid = [[(" ", None, None)] * width for _ in range(height)]
    row = column = at = 0
    ink = paper = None
    while at < len(output):
        match = ESCAPE.match(output, at)
        if not match:
            if 0 <= row < height and 0 <= column < width:
                grid[row][column] = (output[at], ink, paper)
            column, at = column + 1, at + 1
            continue
        values, kind = match.groups()
        at = match.end()
        if kind == "H":
            row, column = (int(v or 1) - 1 for v in values.split(";"))
        elif kind == "m":
            codes = [int(v or 0) for v in values.split(";")]
            while codes:
                code = codes.pop(0)
                if code == 0:
                    ink = paper = None
                elif code in (38, 48) and codes[:1] == [2]:
                    color = tuple(codes[1:4])
                    codes = codes[4:]
                    ink, paper = (color, paper) if code == 38 else (ink, color)
                elif code == 39:
                    ink = None
                elif code == 49:
                    paper = None
    return grid


def reduce(colors, limit):
    """Median cut over the colors in use, weighted by how often they appear."""
    boxes = [list(colors.items())]
    while len(boxes) < limit:

        def spread(box):
            return max(
                max(c[0][i] for c in box) - min(c[0][i] for c in box) for i in range(3)
            ) * (sum(c[1] for c in box) ** 0.35)

        boxes.sort(key=spread)
        box = boxes.pop()
        if len(box) < 2:
            boxes.append(box)
            break
        axis = max(
            range(3),
            key=lambda i: max(c[0][i] for c in box) - min(c[0][i] for c in box),
        )
        box.sort(key=lambda c: c[0][axis])
        half, seen, cut = sum(c[1] for c in box) / 2, 0, 1
        for index, (_, count) in enumerate(box):
            seen += count
            if seen >= half:
                cut = min(max(1, index), len(box) - 1)
                break
        boxes += [box[:cut], box[cut:]]
    palette, table = [], {}
    for box in boxes:
        weight = sum(c[1] for c in box)
        mean = tuple(round(sum(c[0][i] * c[1] for c in box) / weight) for i in range(3))
        for color, _ in box:
            table[color] = len(palette)
        palette.append(mean)
    return palette, table


def worlds(only=()):
    from continuum_code.worlds.engine.singularity import DEFAULTS, THEMES, Engine

    width, height, count, spacing = 92, 27, 8, 0.22
    for name in THEMES:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if only and slug not in only:
            continue
        options = {
            **DEFAULTS,
            "theme": name,
            "color": "truecolor",
            "scene_time": "night",
        }
        if name in ("Retro Sunset", "Floating Islands"):
            options["scene_time"] = "sunset"
        engine = Engine(options)
        clock = engine.react.last
        frames = []
        # Let slow worlds settle before recording a short loop.
        for step in range(60 + count):
            clock += spacing
            output = engine.draw(1, 1, width, height, now=clock, force=True)
            if step >= 60:
                engine.invalidate()
                output = engine.draw(1, 1, width, height, now=clock, force=True)
                frames.append(read_cells(output, width, height))
        colors = {}
        for frame in frames:
            for row in frame:
                for _, ink, paper in row:
                    for color in (ink, paper):
                        if color:
                            colors[color] = colors.get(color, 0) + 1
        palette, table = reduce(colors, len(KEYS) - 1)
        data = {
            "name": name,
            "width": width,
            "height": height,
            "keys": KEYS,
            "palette": [bytes(c).hex() for c in palette],
            "frames": [
                [
                    "".join(c[0] for row in frame for c in row),
                    "".join(
                        " " if c[1] is None else KEYS[table[c[1]]]
                        for row in frame
                        for c in row
                    ),
                    "".join(
                        " " if c[2] is None else KEYS[table[c[2]]]
                        for row in frame
                        for c in row
                    ),
                ]
                for frame in frames
            ],
        }
        for frame in data["frames"]:
            if not frame[2].strip():
                frame[2] = ""
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        path = OUT / f"worlds/{slug}.js"
        path.write_text(f"PD.worldFrames[{json.dumps(slug)}]={text};\n")
        print(slug, path.stat().st_size // 1024, "KB", len(colors), "colors")


if __name__ == "__main__":
    if sys.argv[1:2] == ["font"]:
        font()
    elif sys.argv[1:2] == ["worlds"]:
        worlds(sys.argv[2:])
    else:
        raise SystemExit(__doc__)
