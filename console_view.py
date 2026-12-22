"""TTY composer. Keep commands and prompts on the main thread."""

import codecs
import os
import select
import shutil
import signal
import sys
import termios
import threading
import time
import tty
import unicodedata
from contextlib import contextmanager

from terminal_ui import fit

_active = None
PURPLE = "38;5;183"
GRAY = "38;5;245"
PANEL = "48;5;238"
BLUE = "48;5;75;38;5;16"


def active():
    return _active is not None


def emit(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def paint(value, color):
    return f"\033[{color}m{value}\033[0m"


def cells(value):
    return sum(
        0
        if unicodedata.combining(c)
        else 2
        if unicodedata.east_asian_width(c) in "WF"
        else 1
        for c in value
    )


def at(row, column=1):
    return f"\033[{row};{column}H"


@contextmanager
def interactive():
    global _active
    if (
        not (sys.stdin.isatty() and sys.stdout.isatty())
        or os.getenv("TERM") == "dumb"
        or os.getenv("NO_COLOR")
        or os.getenv("CONTINUUM_SIMPLE")
    ):
        yield
        return
    _active = Composer()
    try:
        emit("\033[?1049h\033[H\033[2J")
        if not os.getenv("CONTINUUM_REDUCE_MOTION"):
            for symbol in ("∞", "⤢", "8", "⤡", "✦", "∞"):
                emit("\r  " + paint(symbol, PURPLE) + "  Continuum Code")
                time.sleep(0.068)
        emit("\r\033[K")
        yield
    finally:
        restore()


def restore():
    global _active
    if _active is not None:
        emit("\033[?2004l\033[0m\033[r\033[?25h\033[?1049l")
        _active = None


@contextmanager
def keys():
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        emit("\033[?2004h")
        yield fd
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, previous)
        emit("\033[?2004l")


def key(fd, decoder):
    chunk = os.read(fd, 1)
    if not chunk:
        raise EOFError
    if chunk == b"\x1b":
        while len(chunk) < 10 and select.select([fd], [], [], 0.025)[0]:
            chunk += os.read(fd, 1)
            if len(chunk) > 2 and (chunk[-1:] in b"~ABCDHF" or chunk[-1:].isalpha()):
                break
    return decoder.decode(chunk)


class Composer:
    def __init__(self):
        self.text = ""
        self.pos = 0
        self.previous = []
        self.menu = 0
        self.dismiss = False
        self.paste = False
        self.size = None
        self.last_menu = 0
        self.session = None
        self.started = None
        self.decoder = codecs.getincrementaldecoder("utf8")("replace")

    def resize(self):
        size = shutil.get_terminal_size()
        if size != self.size:
            self.size = size
            self.width = max(6, size.columns - 1)
            self.bottom = max(2, size.lines - 5)
            self.last_menu = 0
            emit(f"\0337\033[1;{self.bottom}r\0338")

    def choices(self):
        if self.dismiss or not self.text.startswith("/") or " " in self.text:
            return []
        return [c for c in self.commands if c.startswith(self.text)]

    def draw(self, working=False):
        self.resize()
        s = self.session
        h, w = self.bottom, self.width
        items = [] if working else self.choices()
        count = min(len(items), 8, max(0, h - 3))
        self.menu %= max(len(items), 1)
        start = max(0, self.menu - count + 1)
        seq = "\033[?25l"
        for i in range(max(count, self.last_menu, 1)):
            seq += at(h + 1 - i) + "\033[2K"
        self.last_menu = count
        for i, item in enumerate(items[start : start + count]):
            label = fit(item.ljust(15) + self.commands[item], w - 2)
            selected = start + i == self.menu
            seq += at(h + 2 - count + i) + paint(
                (("› " if selected else "  ") + label).ljust(w),
                BLUE if selected else GRAY,
            )
        if working:
            elapsed = time.monotonic() - self.started
            star = (
                "✦"
                if os.getenv("CONTINUUM_REDUCE_MOTION")
                else "✦✧⋆✧"[int(elapsed * 5) % 4]
            )
            seq += at(h + 1) + paint(
                fit(f"{star} Análisis · {int(elapsed)} s · Esc para interrumpir", w),
                PURPLE,
            )
        left = self.text[: self.pos]
        if cells(left) > w - 4:
            left = left[-(w - 5) :]
            while cells(left) > w - 5:
                left = left[1:]
            left = "…" + left
        visible = fit(left + self.text[self.pos :], w - 2)
        bar = "› " + (
            visible if self.text else fit("Escribe un mensaje o / para comandos", w - 2)
        )
        for row, line in enumerate(("", bar, ""), h + 2):
            seq += at(row) + paint(
                line + " " * max(0, w - cells(line)),
                PANEL + (";38;5;249" if not self.text else ""),
            )
        meter = f"~{self.percent}% contexto"
        info = fit(f"{s.model} · {s.root.name} · {s.mode}", max(0, w - len(meter) - 3))
        seq += (
            at(h + 5)
            + "\033[2K"
            + paint(info, "38;5;223")
            + " " * max(1, w - len(meter) - cells(info))
            + paint(fit(meter, w - 1), GRAY)
        )
        emit(seq + at(h + 3, 3 + cells(left)) + "\033[?25h")

    def edit(self, k, working=False):
        if k == "\033[200~":
            self.paste = True
        elif k == "\033[201~":
            self.paste = False
        elif k in ("\x7f", "\b"):
            if self.pos:
                self.text = self.text[: self.pos - 1] + self.text[self.pos :]
                self.pos -= 1
        elif k == "\x1b[D":
            self.pos = max(0, self.pos - 1)
        elif k == "\x1b[C":
            self.pos = min(len(self.text), self.pos + 1)
        elif k in ("\x01", "\x1b[H"):
            self.pos = 0
        elif k in ("\x05", "\x1b[F"):
            self.pos = len(self.text)
        elif k == "\x15":
            self.text = self.text[self.pos :]
            self.pos = 0
        elif k == "\x1b":
            self.dismiss = True
            return
        elif k in ("\x1b[A", "\x1b[B") and not working:
            step = -1 if k.endswith("A") else 1
            if self.choices():
                self.menu += step
            else:
                self.index = max(0, min(len(self.previous), self.index + step))
                self.text = (self.previous + [self.original])[self.index]
                self.pos = len(self.text)
            return
        elif (
            k in ("\t", "\r", "\n")
            and self.choices()
            and not working
            and not self.paste
        ):
            self.text = self.choices()[self.menu % len(self.choices())]
            self.pos = len(self.text)
            self.dismiss = True
            if k != "\t":
                return True
            return
        elif k in ("\r", "\n") and not self.paste and not working:
            return True
        elif k == "\x04" and not self.text and not working:
            raise EOFError
        elif k == "\t" and not working and not self.paste:
            prefix, _, part = self.text.rpartition(" ")
            match = self.complete(prefix, part, 0)
            if match:
                self.text = (prefix + " " if prefix else "") + match
                self.pos = len(self.text)
        elif (
            k
            and (k.isprintable() or self.paste and k in ("\r", "\n", "\t"))
            and len(self.text) < 32000
        ):
            self.text = (
                self.text[: self.pos]
                + (k if k.isprintable() else " ")
                + self.text[self.pos :]
            )
            self.pos += 1
        self.dismiss = False
        self.menu = 0

    def prompt(self, session, percent, commands, complete):
        if session.root != getattr(
            self, "root", None
        ) or session.history is not getattr(self, "history", None):
            self.previous = []
            self.text = ""
            self.pos = 0
        self.history = session.history
        self.root = session.root
        self.session = session
        self.percent = percent
        self.commands = commands
        self.complete = complete
        self.index = len(self.previous)
        self.original = self.text
        self.resize()
        emit("\0337")
        try:
            with keys() as fd:
                while True:
                    self.draw()
                    while not select.select([fd], [], [], 0.15)[0]:
                        if self.size != shutil.get_terminal_size():
                            self.draw()
                    while True:
                        if self.edit(key(fd, self.decoder)):
                            line = self.text.strip()
                            if line:
                                self.previous = (self.previous + [line])[-100:]
                            self.text = ""
                            self.pos = self.menu = 0
                            self.dismiss = False
                            self.started = time.monotonic()
                            return line
                        if not select.select([fd], [], [], 0)[0]:
                            break
        finally:
            emit(
                at(
                    self.bottom + 2 - self.last_menu
                    if self.last_menu
                    else self.bottom + 1
                )
                + "\033[J\0338"
            )
            self.last_menu = 0


def prompt(session, percent, commands, complete):
    return _active.prompt(session, percent, commands, complete)


def message(text):
    if not active():
        return
    w = _active.width
    print(paint(" " * w, PANEL))
    print(paint("› " + text + " " * max(0, w - 2 - cells(text)), PANEL))
    print(paint(" " * w, PANEL))


@contextmanager
def working():
    ui = _active
    if (
        ui is None
        or ui.session is None
        or ui.started is None
        or threading.current_thread() != threading.main_thread()
    ):
        yield
        return
    done = threading.Event()
    with keys() as fd:

        def monitor():
            while not done.is_set():
                ui.draw(True)
                if select.select([fd], [], [], 0.12)[0] and not done.is_set():
                    try:
                        k = key(fd, ui.decoder)
                    except EOFError:
                        return
                    if k == "\x1b":
                        os.kill(os.getpid(), signal.SIGINT)
                        return
                    ui.edit(k, True)

        emit("\0337")
        watcher = threading.Thread(target=monitor, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            done.set()
            watcher.join(0.3)
            emit(at(ui.bottom + 1) + "\033[J\0338")


def welcome(session, commands, hints=True):
    from terminal_ui import Terminal

    if not active():
        return
    Terminal().welcome(session)
    _active.size = None
    _active.resize()
    if hints and _active.bottom >= 12:
        print(paint("\n  Describe una tarea o elige un comando.\n", GRAY))
        for name in (
            "/project",
            "/chats",
            "/status",
            "/permissions",
            "/model",
            "/help",
        ):
            print(
                "  "
                + name.ljust(15)
                + paint(fit(commands[name], _active.width - 18), GRAY)
            )
    if session.store.id is None and session.store.latest_id() is not None:
        print(paint("  /resume        Última sesión · /chats para elegir", GRAY))


def details(lines):
    """Page long reviews in the alternate screen, including very wide lines."""
    if not active():
        for line in lines:
            print(line)
        return
    ui = _active
    ui.resize()
    used = 0
    for line in lines:
        for part in line.expandtabs(4).split("\n"):
            offset = 0
            while True:
                if used >= max(1, ui.bottom - 3):
                    with keys() as fd:
                        emit(
                            paint(
                                fit(
                                    "  Espacio para seguir · Esc para cancelar",
                                    ui.width,
                                ),
                                GRAY,
                            )
                        )
                        try:
                            while True:
                                k = key(fd, ui.decoder)
                                if k in ("q", "\x1b", "\x04"):
                                    raise KeyboardInterrupt
                                if k in (" ", "\r", "\n"):
                                    break
                        finally:
                            emit("\r\033[K")
                    ui.resize()
                    used = 0
                end = offset
                width = 0
                while end < len(part):
                    width += cells(part[end])
                    if width > ui.width:
                        break
                    end += 1
                print(part[offset:end])
                used += 1
                if end >= len(part):
                    break
                offset = end


def chat_lines(rows, width, selected, query, pending, offset, more):
    title = "Chats pendientes" if pending else "Chats del proyecto"
    page = (
        f" · {offset + 1}–{offset + len(rows)}" + ("+" if more else "") if rows else ""
    )
    yield paint(fit("  " + title + page, width), PURPLE)
    yield fit("  Buscar › " + query + "▏", width)
    if not rows:
        yield paint(
            fit(
                "  Sin coincidencias" if query or pending else "  Sin chats guardados",
                width,
            ),
            GRAY,
        )
    for i, row in enumerate(rows):
        prefix = ("› " if selected == i else "  ") + f"#{row.number} "
        if width >= 64:
            prefix += row.when + "  "
        suffix = (" · actual" if row.current else "") + (
            " · " + row.status if row.pending else ""
        )
        label = fit(row.label, width - cells(prefix + suffix))
        line = fit(prefix + label + suffix, width)
        if selected == i:
            line = paint(line + " " * (width - cells(line)), BLUE)
        yield line
    hint = "↑↓ elegir · Enter abrir · Esc salir · Tab " + (
        "todos" if pending else "pendientes"
    )
    yield paint(
        fit("  " + (hint if width >= 55 else "↑↓  Enter  Esc  Tab filtro"), width), GRAY
    )


def pick_chat(store, query=""):
    """Inline, read-only picker. Only an explicit Enter returns a session ID."""
    ui = _active
    pending = pasting = False
    selected = offset = 0
    loaded = None
    decoder = codecs.getincrementaldecoder("utf8")("replace")
    with keys() as fd:
        try:
            while True:
                ui.resize()
                if ui.bottom < 5 or ui.width < 24:
                    raise ValueError("Amplía la terminal o usa /sessions.")
                size = min(10, ui.bottom - 4)
                target = (query, pending, offset, size)
                if loaded != target and not pasting:
                    rows = store.chat_rows(query, pending, offset, size + 1)
                    loaded = target
                visible = rows[:size]
                selected = max(0, min(selected, len(visible) - 1))
                lines = list(
                    chat_lines(
                        visible,
                        ui.width,
                        selected,
                        query,
                        pending,
                        offset,
                        len(rows) > size,
                    )
                )
                emit(
                    "\033[?25l\r\033[J"
                    + "\r\n".join(lines)
                    + f"\r\033[{len(lines) - 1}A"
                )
                while (
                    not select.select([fd], [], [], 0.15)[0]
                    and ui.size == shutil.get_terminal_size()
                ):
                    pass
                if ui.size != shutil.get_terminal_size():
                    continue
                k = key(fd, decoder)
                if k in ("\033[200~", "\033[201~"):
                    pasting = k == "\033[200~"
                elif k in ("\x1b", "\x04"):
                    return None
                elif k and k.isprintable() and len(query) < 160:
                    query += k
                    selected = offset = 0
                elif pasting:
                    continue
                elif k in ("\r", "\n") and visible:
                    return visible[selected].number
                elif k in ("\x7f", "\b", "\x15", "\t"):
                    if k == "\t":
                        pending = not pending
                    else:
                        query = "" if k == "\x15" else query[:-1]
                    selected = offset = 0
                elif k in ("\033[B", "\033[6~"):
                    if selected + 1 < len(visible) and k == "\033[B":
                        selected += 1
                    elif len(rows) > size:
                        offset += size
                        selected = 0
                elif k in ("\033[A", "\033[5~"):
                    if selected and k == "\033[A":
                        selected -= 1
                    elif offset:
                        step = min(size, offset)
                        offset -= step
                        selected = step - 1 if k == "\033[A" else 0
        finally:
            emit("\r\033[J\033[?25h")
