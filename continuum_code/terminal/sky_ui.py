"""Responsive layout for the native editor. Every result is a bounded ANSI string."""

from continuum_code.terminal import banner
from continuum_code.terminal.terminal_ui import VERSION, fit, message_hint
from continuum_code.worlds.engine.singularity import _ink, backdrop, ink, rgb
from continuum_code.worlds.gallery import catalog

CARDS = {
    **catalog.CARDS,
    "Milky Way": (
        "MILKY WAY",
        (
            "Type: Barred spiral galaxy",
            "Diameter: ~100,000 light-years",
            "Stars: ~100-400 billion",
            "Age: ~13.6 billion years",
        ),
    ),
    "TON 618": (
        "TON 618",
        (
            "Quasar / supermassive BH",
            "Mass ~66B solar (est.)",
            "Redshift z ~2.2",
            "H-beta ~10,500 km/s",
        ),
    ),
    "wr124-stellar-genesis": (
        "WR 124",
        (
            "Wolf-Rayet Star",
            "Constellation: Sagitta",
            "Distance: ~15-21k ly (est.)",
            "Mass: ~30 solar (est.)",
            "Nebula: M1-67",
        ),
    ),
    "Winter Wonderland": (
        "WINTER WONDERLAND",
        (
            "Christmas Edition",
            "Cabin, lake and pine forest",
            "Living sky and weather",
            "/theme to change worlds",
        ),
    ),
}


def at(y, x=1):
    return f"\033[{y};{x}H"


def code(color, mode):
    """The bare SGR parameters of a color."""
    return _ink(color, mode)[2:-1]


def tint(text, color, mode):
    return ink(rgb(color), mode) + text


def layout(width, height, options=None):
    wide = width >= 114 and height >= 22
    size = (options or {}).get("banner_size", "auto")
    logo = banner.logo(width, height, size, scene=True)
    rows = 8 if wide else (len(logo) + 4 if height >= 19 else 3)
    if height < 12:
        rows = 1
    return wide, logo, rows


def header_height(width, height, options=None):
    return layout(width, height, options)[2]


def header(
    width, height, model, percent, mode, ascii_only, theme="TON 618", *, options=None
):
    """Reserve a header band and center the wordmark in the terminal itself."""
    bg = backdrop(mode)
    wide, logo, rows = layout(width, height, options)
    parts = [bg]
    for y in range(rows):
        parts.extend((at(y + 1), " " * width))

    def label(y, x, text, color, limit):
        if 0 < y <= rows and 0 < x <= width:
            label_text = fit(text, min(width - x + 1, limit))
            if ascii_only:
                label_text = label_text.replace("…", "~")
            parts.extend((at(y, x), tint(label_text, color, mode)))

    if rows > 1:
        options = (options or {}) | {"ascii": ascii_only}
        first = (rows - len(logo)) // 2 + 1 if wide else 1 + (rows > 4)
        for j, (line, color) in enumerate(
            banner.render(width, height, options, scene=True)
        ):
            label(first + j, (width - len(line)) // 2 + 1, line, color, width)
        divider = (
            "----------   ~   ----------"
            if ascii_only
            else "──────────   ∞   ──────────"
        )
        label(
            rows if wide else (rows - 1 if rows > 3 else 2),
            (width - len(divider)) // 2 + 1,
            divider,
            "e9caff",
            width,
        )
    if wide:
        gap = (width - len(logo[0])) // 2 - 2
        mark = "~" if ascii_only else "∞"
        info = [
            f"{mark} PatchDawn v{VERSION}",
            "harness   PatchDawn",
            "model     " + str(model),
            "provider  " + model.provider,
            "status    IDLE",
            f"context   ~{100 - percent}% free"
            if percent is not None
            else "context   unavailable",
        ]
        for y, item in enumerate(info, 2):
            label(y, 3, item, "f4c4ff" if y == 2 else "bcb4dc", gap - 1)
        box = min(gap - 1, 35)
        left = width - box - 1
        tl, tr, bl, br, v, hr = "++++|-" if ascii_only else "╭╮╰╯│─"
        title, facts = CARDS.get(theme, CARDS["TON 618"])
        title = f"[ {title} ]"
        label(
            2, left, tl + hr + title + hr * (box - 3 - len(title)) + tr, "de75ff", box
        )
        for y, line in enumerate(facts, 3):
            label(y, left, v, "744599", 1)
            label(y, left + 2, line, "c1b6d8", box - 4)
            label(y, left + box - 1, v, "744599", 1)
        label(3 + len(facts), left, bl + hr * (box - 2) + br, "744599", box)
    else:
        info = f"PatchDawn {VERSION}  IDLE  {model.provider}  {model}"
        if width > 62:
            info += f"  |  {CARDS[theme][0] if theme in CARDS else theme}"
        label(rows, 2, info, "c5b5ec", width - 2)
    return "".join(parts) + "\033[0m", rows


def dock(ui, visible):
    w = ui.width
    h = ui.bottom
    mode = ui.engine.mode
    ascii_only = ui.options["ascii"]
    tl, tr, bl, br, v, hr = "++++|-" if ascii_only else "╭╮╰╯│─"
    hint = "Enter to send" if w >= 70 and not ui.text else ""
    line = visible if ui.text else message_hint(w - 7 - len(hint))
    if ascii_only and not ui.text:
        line = line.replace("…", "~")
    from continuum_code.terminal.console_view import cells

    color = "dda1ff"
    middle = tint(v + " > ", color, mode) + tint(
        line, "f7edff" if ui.text else "aea6c2", mode
    )
    middle += (
        " " * max(0, w - 6 - cells(line) - len(hint))
        + tint(hint, "a787c9", mode)
        + tint(" " + v, color, mode)
    )
    return "".join(
        (
            backdrop(mode),
            at(h + 2),
            tint(tl + hr * (w - 2) + tr, "ae59df", mode),
            at(h + 3),
            middle,
            at(h + 4),
            tint(bl + hr * (w - 2) + br, "ae59df", mode),
            "\033[0m",
        )
    )
