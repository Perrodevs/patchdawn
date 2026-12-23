"""TTY composer. Keep commands and prompts on the main thread."""

import codecs
import math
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
from enum import Enum, auto
from functools import lru_cache

import sky_ui
from singularity import DEFAULTS, THEMES, Engine, backdrop, depth
from terminal_ui import VERSION, fit


class Stage(Enum):
    BOOT = auto()
    PROJECT_SELECTION = auto()
    MODE_SELECTION = auto()
    SESSION_INITIALIZATION = auto()
    WELCOME = auto()
    ACTIVE_SESSION = auto()
    SHUTDOWN = auto()


def stage(value):
    if _active:
        _active.stage = value


_active = None
_output = threading.RLock()
PURPLE = "38;5;183"
GRAY = "38;5;245"
PANEL = "48;5;238"
BLUE = "48;5;75;38;5;16"


def active():
    return _active is not None


def current():
    return _active


def configure(options):
    if active() and options != _active.options:
        ui = _active
        ui.options = options
        if ui._engine:
            ui.engine = Engine(ui.options, ui.engine.react)
        ui.badge = None
        ui.size = None
        if ui.size is not None or ui.session:
            ui.resize()


def emit(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def paint(value, color):
    if active() and _active.color_mode == "mono":
        return f"\033[7m{value}\033[0m" if color == BLUE else value
    if active() and _active.color_mode == "16":
        if color.startswith(PANEL):
            color = "100;97"
        elif color == BLUE:
            color = "104;97"
        elif color.startswith("38;5;"):
            color = {GRAY: "90", "38;5;223": "93", "38;5;117": "96"}.get(color, "95")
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
        or shutil.get_terminal_size().lines < 9
        or shutil.get_terminal_size().columns < 24
    ):
        yield
        return
    from preferences import BASE, read
    from storage import home

    try:
        global_options = BASE | read(home() / "settings.json")
    except (OSError, ValueError, RecursionError):
        # Preferences handles recovery once the project lock is available.
        global_options = BASE

    def terminate(signum, frame):
        raise SystemExit(128 + signum)

    _active = Composer(global_options)
    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        emit("\033[?1049h\033[H\033[2J")
        yield
    finally:
        try:
            restore()
        finally:
            signal.signal(signal.SIGTERM, previous)


def restore():
    global _active
    if _active is not None:
        stage(Stage.SHUTDOWN)
        try:
            emit("\033[?1006l\033[?1000l\033[?2004l\033[0m\033[r\033[?25h\033[?1049l")
        finally:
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


# Unicode braille cells hold two columns of four dots.
DOTS = ((1, 8), (2, 16), (4, 32), (64, 128))


@lru_cache(maxsize=64)
def infinity(rows, frame):
    """Project a round lavender stroke into terminal cells, rotating around Y."""
    width = 4 * rows
    pixels = [[0] * width for _ in range(rows)]
    angle = math.pi * frame / 18
    radius = max(1, rows * 0.29)
    # Trace the two loops at sub-dot intervals, then fill a circular brush.
    for i in range(width * 8):
        t = math.tau * i / (width * 8)
        x = (width - radius) * math.sin(t) * (1 - 0.30 * math.cos(t) ** 2)
        z = radius * math.cos(t)
        cx = width - 0.5 + x * math.cos(angle) + z * math.sin(angle)
        cy = rows * 2 - 0.5 + (rows * 2 - radius) * math.sin(2 * t)
        for y in range(
            max(0, math.ceil(cy - radius)), min(4 * rows, int(cy + radius) + 1)
        ):
            dx = math.sqrt(max(0, radius**2 - (y - cy) ** 2))
            for col in range(
                max(0, math.ceil(cx - dx)), min(2 * width, int(cx + dx) + 1)
            ):
                pixels[y // 4][col // 2] |= DOTS[y % 4][col % 2]
    return tuple(
        "".join(chr(0x2800 + dots) if dots else " " for dots in row) for row in pixels
    )


def draw_infinity(top, left, height, frame):
    return "".join(
        at(top + i, left) + paint(line, "38;5;141")
        for i, line in enumerate(infinity(height, frame))
    )


class Composer:
    def __init__(self, options=None):
        self.text = ""
        self.pos = 0
        self.previous = []
        self.menu = 0
        self.dismiss = False
        self.paste = False
        self.size = None
        self.mark = None
        self.header = 0
        self.intro = 0
        self.last_menu = 0
        self.session = None
        self.started = None
        self.options = (options or DEFAULTS).copy()
        self._engine = None
        self.stage = Stage.BOOT
        self.full = False
        self.cursor = 3
        self.compact = False
        self.margin = 0
        self.label = ""
        self.badge = None
        self.decoder = codecs.getincrementaldecoder("utf8")("replace")

    @property
    def color_mode(self):
        return self._engine.mode if self._engine else depth(self.options["color"])

    @property
    def engine(self):
        if self._engine is None:
            self._engine = Engine(self.options)
        return self._engine

    @engine.setter
    def engine(self, engine):
        self._engine = engine

    def resize(self):
        size = shutil.get_terminal_size()
        if size != self.size:
            self.size = size
            self.width = max(6, size.columns - 1)
            self.bottom = max(2, size.lines - 5)
            self.last_menu = 0
            previous_margin = self.margin
            self.margin = (
                3
                if self.compact
                and self.cosmic
                and self.width >= 58
                and self.bottom >= 14
                else 0
            )
            self.badge = None
            if self._engine:
                self._engine.clear()
            if previous_margin and not self.margin:
                emit(
                    "\0337" + "".join(at(i) + "\033[2K" for i in range(1, 4)) + "\0338"
                )
            emit(f"\0337\033[{self.margin + 1};{self.bottom}r\0338")

    def indicator(self):
        """Only the first three reserved rows can be animated during chat."""
        if not self.margin or self.engine.react.state == "STREAMING":
            return ""
        engine = self.engine
        state = engine.react.state
        if (
            state in ("SUCCESS", "ERROR", "CANCELLED")
            and time.monotonic() - engine.react.since > 0.95
        ):
            engine.react.set("IDLE")
            state = "IDLE"
            self.label = ""
        badge = (state, self.label, self.width, self.session.mode, self.session.model)
        seq = ""
        if self.badge != badge:
            self.badge = badge
            w = self.width - 24 if self.options["conversation"] else self.width
            color = {
                "ERROR": "ff846e",
                "THINKING": "ffcb76",
                "EXECUTING": "87afff",
                "WAITING FOR APPROVAL": "ffbf63",
                "SUCCESS": "ffe0a4",
            }.get(state, "c497ff")
            for y, text in enumerate(
                (
                    f"  CONTINUUM CODE  v{VERSION} / {self.session.mode}",
                    f"  {state}  {self.label}",
                    "",
                ),
                1,
            ):
                seq += (
                    at(y)
                    + backdrop(engine.mode)
                    + sky_ui.tint(
                        fit(text, w).ljust(w),
                        color if y == 2 else "b8a4db",
                        engine.mode,
                    )
                    + "\033[0m"
                )
        busy = state in ("EXECUTING", "THINKING")
        if self.options["conversation"] and not (busy and self.options["pause_busy"]):
            seq += engine.draw(1, self.width - 23, 24, 3)
        return seq

    def shrink(self, fd):
        # Before dispatch only. A queued keystroke skips the transition.
        if (
            not self.full
            or not self.engine.motion
            or self.engine.slow
            or self.last_menu
            or not self.options["conversation"]
        ):
            return
        start = time.monotonic()
        w, h = min(self.width, 240), min(self.bottom - self.header, 86)
        if h < 9:
            return
        for factor in (0.78, 0.52, 0.31, 0.16):
            if (
                self.size != shutil.get_terminal_size()
                or time.monotonic() - start > 0.16
                or select.select([fd], [], [], 0)[0]
            ):
                break
            width = max(12, int(w * factor))
            height = max(3, int(h * factor))
            y = self.header + 1 + (self.bottom - self.header - height) // 2
            x = (self.width - width) // 2 + 1
            blank = backdrop(self.engine.mode) + "".join(
                at(i) + " " * self.width
                for i in range(self.header + 1, self.bottom + 1)
            )
            emit(
                "\033[?25l" + blank + self.engine.draw(y, x, width, height) + "\033[0m"
            )
            if select.select([fd], [], [], 0.026)[0]:
                break
        emit("\033[?25h")

    def choices(self):
        if self.dismiss or not self.text.startswith("/") or " " in self.text:
            return []
        return [c for c in self.commands if c.startswith(self.text)]

    @property
    def cosmic(self):
        return (
            self.options["ambient"]
            and self.options["theme"] in THEMES
            and self.width >= 32
            and self.bottom >= 9
        )

    def scene(self, menu=0):
        if not self.full or not self.cosmic:
            return ""
        top = self.header + 1
        height = self.bottom - self.header - max(menu - 1, 0)
        if height < 3:
            return ""
        width = min(self.width, 240)
        rows = min(height, 86)
        return self.engine.draw(
            top + (height - rows) // 2, (self.width - width) // 2 + 1, width, rows
        )

    def tick(self):
        if self.engine.react.state == "STREAMING":
            return
        if self.full:
            delta = self.scene(self.last_menu)
        elif self.compact:
            delta = self.indicator()
        elif self.mark:
            delta = self.watermark(True)
        else:
            return
        if delta:
            emit("\033[?25l" + delta + at(self.bottom + 3, self.cursor) + "\033[?25h")

    def watermark(self, visible):
        """Draw only on the empty welcome screen. Never scroll chat or menu rows."""
        rows = min(12, self.width // 5, self.bottom - self.header - 3)
        mark = None
        if (
            visible
            and self.options["ambient"]
            and not self.options["ascii"]
            and self.header
            and rows >= 4
        ):
            elapsed = time.monotonic() - self.intro
            frame = 0
            if self.engine.motion and 0.32 < elapsed < 1.76:
                frame = round((elapsed - 0.32) * 12.5) % 18
            mark = (
                (self.header + self.bottom - rows) // 2 + 1,
                (self.width - 4 * rows) // 2 + 1,
                rows,
                frame,
            )
        if self.mark == mark:
            return ""
        seq = ""
        if self.mark and (not mark or self.mark[:3] != mark[:3]):
            top, left, height, _ = self.mark
            for y in range(top, min(top + height, self.bottom + 1)):
                if left <= self.width:
                    seq += at(y, left) + " " * min(height * 4, self.width - left + 1)
        self.mark = mark
        if mark:
            seq += draw_infinity(*mark)
        return seq

    def draw(self, working=False):
        self.resize()
        s = self.session
        h, w = self.bottom, self.width
        items = [] if working else self.choices()
        count = min(len(items), 8, max(0, h - 3 - self.margin))
        self.menu %= max(len(items), 1)
        start = max(0, self.menu - count + 1)
        seq = "\033[?25l" + self.indicator()
        if self.full:
            for i in range(max(self.last_menu - count, 0)):
                seq += at(h + 2 - self.last_menu + i) + "\033[2K"
            seq += self.scene(count)
        else:
            seq += self.watermark(
                not working and not items and not self.text and not s.history
            )
        for i in range(max(count, 1 if self.full else self.last_menu, 1)):
            seq += at(h + 1 - i) + "\033[2K"
        if self.full and not count:
            seq += at(h + 1) + backdrop(self.engine.mode) + " " * w + "\033[0m"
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
            star = "✦" if not self.engine.motion else "✦✧⋆✧"[int(elapsed * 5) % 4]
            if self.options["ascii"]:
                star = "*"
            seq += at(h + 1) + paint(
                fit(
                    f"{star} Working · {self.label} · {int(elapsed)} s · Esc to interrupt"
                    + (" · /pause · /cancel" if getattr(s, "task_id", None) else ""),
                    w,
                ),
                PURPLE,
            )
        left = self.text[: self.pos]
        boxed = self.cosmic and w >= 36
        space = w - 6 if boxed else w - 2
        if cells(left) > space:
            left = left[-(space - 1) :]
            while cells(left) > space - 1:
                left = left[1:]
            left = ("<" if self.options["ascii"] else "…") + left
        visible = fit(left + self.text[self.pos :], space)
        bar = "› " + (
            visible if self.text else fit("Type a message or / for commands", w - 2)
        )
        if boxed:
            seq += sky_ui.dock(self, visible)
        else:
            for row, line in enumerate(("", bar, ""), h + 2):
                seq += at(row) + paint(
                    line + " " * max(0, w - cells(line)),
                    PANEL + (";38;5;249" if not self.text else ""),
                )
        meter = f"~{self.percent}% context"
        info = fit(f"{s.model} · {s.root.name} · {s.mode}", max(0, w - len(meter) - 3))
        if self.full:
            meta = fit(f" {s.root.name}  /  {s.mode}", max(0, w - len(meter) - 2))
            seq += (
                at(h + 5)
                + backdrop(self.engine.mode)
                + sky_ui.tint(
                    meta + " " * (w - cells(meta) - len(meter) - 1) + meter + " ",
                    "a692ba",
                    self.engine.mode,
                )
                + "\033[0m"
            )
        else:
            seq += (
                at(h + 5)
                + "\033[2K"
                + paint(info, "38;5;223")
                + " " * max(1, w - len(meter) - cells(info))
                + paint(fit(meter, w - 1), GRAY)
            )
        self.cursor = (5 if boxed else 3) + cells(left)
        emit(seq + at(h + 3, self.cursor) + "\033[?25h")

    def edit(self, k, working=False):
        if (
            k == "\x07"
            and not self.paste
            and not self.text
            and not working
            and self.options.get("shortcut", True)
        ):
            self.text = "/settings"
            return True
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
        if self.full and getattr(self, "percent", None) != percent:
            self.percent = percent
            welcome(session, commands)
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
                    while not select.select(
                        [fd],
                        [],
                        [],
                        max(0.004, min(0.15, self.engine.due - time.monotonic()))
                        if self.full
                        and self.engine.motion
                        and self.engine.region
                        and self.bottom - self.header - self.last_menu >= 2
                        else 0.08
                        if self.mark and time.monotonic() - self.intro < 1.85
                        else 0.15,
                    )[0]:
                        if self.size != shutil.get_terminal_size():
                            if self.header:
                                intro = self.intro
                                welcome(session, commands)
                                self.intro = intro
                                emit("\0337")
                            self.draw()
                        else:
                            self.tick()
                    while True:
                        if self.edit(key(fd, self.decoder)):
                            line = self.text.strip()
                            if line and not line.startswith("/"):
                                self.shrink(fd)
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
                self.watermark(False)
                + at(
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


def event(state, label=""):
    if active():
        _active.label = label
        _active.engine.react.set(state)
        _active.engine.due = 0


@contextmanager
def output_stream():
    """Serialize a response write, whether one complete reply or multiple chunks."""
    with _output:
        event("STREAMING")
        try:
            yield
        finally:
            event("IDLE")


def approval(question):
    ui = _active
    if not ui or not ui.margin or not sys.stdin.isatty():
        return input(question)
    event("WAITING FOR APPROVAL")
    emit("\0337" + ui.indicator() + "\0338" + question)
    try:
        while not select.select([sys.stdin], [], [], 0.12)[0]:
            if ui.size == shutil.get_terminal_size():
                delta = ui.indicator()
                if delta:
                    emit("\0337" + delta + "\0338")
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        return line.rstrip("\r\n")
    finally:
        event("IDLE")


@contextmanager
def working(tool=""):
    ui = _active
    if (
        ui is None
        or ui.session is None
        or ui.started is None
        or threading.current_thread() != threading.main_thread()
    ):
        yield
        return
    event("EXECUTING" if tool else "THINKING", tool or ui.session.model.provider)
    done = threading.Event()
    with keys() as fd:

        def monitor():
            changed = True
            second = -1
            while not done.is_set():
                with _output:
                    if done.is_set():
                        return
                    if ui.engine.react.state != "STREAMING":
                        if (
                            changed
                            or second != int(time.monotonic())
                            or ui.size != shutil.get_terminal_size()
                        ):
                            ui.draw(True)
                            second = int(time.monotonic())
                            changed = False
                        else:
                            ui.tick()
                if select.select([fd], [], [], 0.06)[0] and not done.is_set():
                    changed = True
                    try:
                        k = key(fd, ui.decoder)
                    except EOFError:
                        return
                    if (
                        k in ("\r", "\n")
                        and not ui.paste
                        and ui.text.strip() in ("/pause", "/cancel")
                        and getattr(ui.session, "task_id", None)
                    ):
                        ui.session.task_action = ui.text.strip()
                        ui.text = ""
                        ui.pos = ui.menu = 0
                        k = "\x1b"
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
            watcher.join()
            event("IDLE")
            emit(at(ui.bottom + 1) + "\033[J\0338")


def welcome(session, commands, hints=True):
    from terminal_ui import Terminal

    if not active():
        return
    fresh = hints and not session.history
    stage(Stage.WELCOME if fresh else Stage.ACTIVE_SESSION)
    ui = _active
    ui.compact = not fresh
    ui.size = None
    ui.resize()
    ui.full = fresh and ui.cosmic
    ui.mark = None
    ui.engine.clear()
    if ui.full:
        layout, ui.header = sky_ui.header(
            ui.width,
            ui.bottom,
            session.model,
            getattr(ui, "percent", None),
            ui.engine.mode,
            ui.options["ascii"],
        )
        emit("\033[H\033[2J" + layout + at(ui.header + 1))
        return
    if ui.compact and ui.cosmic:
        ui.header = 0
        ui.session = session
        emit("\033[H\033[2J" + ui.indicator() + at(ui.margin + 1))
        return
    rows = Terminal().welcome(session, banner=fresh)
    _active.header = 0
    _active.mark = None
    _active.size = None
    _active.resize()
    if not fresh:
        return
    # Leave room for the mark, the input dock and a possible pause notice.
    if _active.width >= 39 and _active.bottom - rows >= 10:
        names = ("/project", "/chats", "/status", "/permissions", "/model", "/help")
        if _active.bottom - rows < 17:
            names = ("/chats", "/status", "/help")
        else:
            print(paint("\n  Describe a task or try a command.\n", GRAY))
            rows += 3
        if (
            session.store.id is None
            and "/tasks" in commands
            and session.store.unfinished()
        ):
            names = (*names[:-1], "/tasks")
        for name in names:
            print(
                "  "
                + name.ljust(15)
                + paint(fit(commands[name], _active.width - 18), GRAY)
            )
            rows += 1
        if session.store.id is None and session.store.latest_id() is not None:
            print(
                paint(
                    fit(
                        "  /resume        Resume the last session · /chats to browse",
                        _active.width,
                    ),
                    GRAY,
                )
            )
            rows += 1
    _active.header = rows
    _active.intro = time.monotonic()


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
                if used >= max(1, ui.bottom - 3 - ui.margin):
                    with keys() as fd:
                        emit(
                            paint(
                                fit(
                                    "  Space to continue · Esc to cancel",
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
    title = "Pending chats" if pending else "Project chats"
    page = (
        f" · {offset + 1}–{offset + len(rows)}" + ("+" if more else "") if rows else ""
    )
    yield paint(fit("  " + title + page, width), PURPLE)
    yield fit("  Search › " + query + "▏", width)
    if not rows:
        yield paint(
            fit(
                "  No matches" if query or pending else "  No saved chats",
                width,
            ),
            GRAY,
        )
    for i, row in enumerate(rows):
        prefix = ("› " if selected == i else "  ") + f"#{row.number} "
        if width >= 64:
            prefix += row.when + "  "
        suffix = (" · current" if row.current else "") + (
            " · " + row.status if row.pending else ""
        )
        label = fit(row.label, width - cells(prefix + suffix))
        line = fit(prefix + label + suffix, width)
        if selected == i:
            line = paint(line + " " * (width - cells(line)), BLUE)
        yield line
    hint = "↑↓ select · Enter open · Esc close · Tab " + (
        "all" if pending else "pending"
    )
    yield paint(
        fit("  " + (hint if width >= 55 else "↑↓  Enter  Esc  Tab filter"), width), GRAY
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
                    raise ValueError("Enlarge the terminal or use /sessions.")
                size = min(10, ui.bottom - 4 - ui.margin)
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
