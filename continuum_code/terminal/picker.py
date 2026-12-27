"""A small list to move through with the keyboard. It never changes data itself."""

import codecs
import select
import shutil

from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import t


def frame_lines(title, rows, selected, offset, size, width, hint, query=None):
    """Draw one page. Every line fits the width, so nothing wraps or scrolls."""
    page = rows[offset : offset + size]
    where = f" · {offset + 1}–{offset + len(page)} of {len(rows)}" if rows else ""
    yield view.paint(view.fit("  " + title + where, width), view.PURPLE)
    if query is not None:
        tip = "" if query else t("  Type to filter")
        while query and view.cells("  Search › " + query + "▏") > width:
            query = query[1:]
        yield view.fit(t("  Search › ") + query + "▏" + tip, width)
    if not page:
        yield view.paint(view.fit(t("  Nothing here"), width), view.GRAY)
    for i, (_, text) in enumerate(page):
        line = view.fit(("› " if offset + i == selected else "  ") + text, width)
        if offset + i == selected:
            line = view.paint(line + " " * (width - view.cells(line)), view.BLUE)
        yield line
    yield view.paint(view.fit("  " + hint, width), view.GRAY)


def choose(title, rows, *, actions=None, hint="", search=False, start=0):
    """Return (action, key) for the chosen row, or None after Esc.

    Rows are (key, text). Without a full-screen console the caller prints a list.
    With search on, letters filter the rows and only Enter chooses.
    """
    ui = view.current_composer()
    if ui is None:
        return None
    actions = {} if search else dict(actions or {})
    hint = hint or t("Enter open · Esc close")
    decoder = codecs.getincrementaldecoder("utf8")("replace")
    query, pasting = "", False
    selected, offset = start, 0
    with view.keys() as fd:
        try:
            while True:
                ui.resize()
                if ui.bottom < 5 or ui.width < 24:
                    raise ValueError("Enlarge the terminal to use this list.")
                words = query.casefold().split()
                shown = [
                    row for row in rows if all(w in row[1].casefold() for w in words)
                ]
                size = max(1, ui.bottom - 3 - ui.margin - bool(search))
                selected = max(0, min(selected, len(shown) - 1))
                offset = min(offset, selected)
                offset = max(offset, selected - size + 1)
                lines = frame_lines(
                    title,
                    shown,
                    selected,
                    offset,
                    size,
                    ui.width,
                    hint,
                    query if search else None,
                )
                view.frame(
                    "\033[?25l"
                    + view.at(1)
                    + "\033[J"
                    + "".join(view.at(i + 1) + line for i, line in enumerate(lines))
                )
                while (
                    not select.select([fd], [], [], 0.15)[0]
                    and ui.size == shutil.get_terminal_size()
                ):
                    pass
                if ui.size != shutil.get_terminal_size():
                    continue
                k = view.navigation_key(view.key(fd, decoder, pasting=pasting))
                if k in ("\033[200~", "\033[201~"):
                    pasting = k == "\033[200~"
                elif k in ("\x1b", "\x04"):
                    return None
                elif search and k and k.isprintable() and len(query) < 160:
                    query, selected = query + k, 0
                elif pasting:
                    continue
                elif search and k in ("\x7f", "\b", "\x15"):
                    query, selected = "" if k == "\x15" else query[:-1], 0
                elif k in ("\r", "\n") and shown:
                    return "open", shown[selected][0]
                elif k in actions:
                    return actions[k], shown[selected][0] if shown else None
                elif k in ("\033[B", "\033[A"):
                    selected += 1 if k == "\033[B" else -1
                elif k in ("\033[6~", "\033[5~"):
                    selected += size if k == "\033[6~" else -size
        finally:
            ui.engine.invalidate()
            view.emit("\033[?25h")
