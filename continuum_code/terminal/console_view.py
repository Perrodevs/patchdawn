"""TTY composer. Keep commands and prompts on the main thread."""

import codecs
import fcntl
import io
import math
import os
import re
import select
import shutil
import signal
import struct
import sys
import termios
import threading
import time
import tty
from contextlib import contextmanager, redirect_stdout, suppress
from dataclasses import dataclass, replace
from enum import Enum, auto
from functools import lru_cache

from continuum_code.core import activity
from continuum_code.core.monitor import Monitor
from continuum_code.memory import chat_library, observations
from continuum_code.terminal import accessibility, discovery, sky_ui
from continuum_code.terminal.language import t
from continuum_code.terminal.terminal_ui import VERSION, fit, message_hint
from continuum_code.terminal.transcript import (
    MUTED,
    SessionOutput,
    Transcript,
    cells,
    wrap,
)
from continuum_code.worlds.engine.singularity import (
    DEFAULTS,
    THEMES,
    Engine,
    backdrop,
    depth,
)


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
        if value in (Stage.MODE_SELECTION, Stage.PROJECT_SELECTION, Stage.SHUTDOWN):
            _active.compact = False
            _active.full = False


CLEAR = "\033[r\033[H\033[2J"
_remote = None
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


def current_composer():
    """The full-screen console, or None for line mode, editors and small windows."""
    return _active if _active and not _remote else None


def configure(options):
    repaint = accessibility.configure(options)
    if active() and repaint:
        # Colors live in cached rows and in the scene's buffers.
        frame(at(1) + backdrop(_active.color_mode) + "\033[2J\033[0m")
        _active.engine.invalidate()
        _active.options = {}
    options = accessibility.adapt(options)
    if active() and options != _active.options:
        ui = _active
        ui.options = options
        if ui._engine:
            old = ui.engine
            ui.engine = Engine(ui.options, old.react)
            if old.options["theme"] != ui.options["theme"]:
                ui.engine.reveal(time.monotonic())
        ui.badge = None
        ui.size = None
        if ui.session:
            ui.resize()


def emit(text):
    with _output:
        terminal = sys.stdout
        if isinstance(terminal, SessionOutput):
            terminal = terminal.terminal
        terminal.write(text)
        terminal.flush()


def frame(text):
    # Disable wrapping only for this bounded frame, including its last cell.
    if text:
        start = time.perf_counter()
        emit("\033[?7l" + text + "\033[?7h")
        if _active is not None and _active._engine is not None:
            _active.engine.record_write(time.perf_counter() - start)


def _light_code(color):
    """Colors that stay readable on a light and on a dark terminal."""
    mode = _active.color_mode if active() else depth()
    if color == BLUE:
        return "104;30" if mode == "16" else color
    if color.startswith(PANEL):
        return "47;30" if mode == "16" else "48;5;254;38;5;16"
    if not color.startswith("38;5;"):
        return color
    if mode == "16":
        return {GRAY: "90", "38;5;117": "34"}.get(color, "35")
    tone = accessibility.middle(accessibility.xterm(int(color[5:])))
    return sky_ui.code(tone, mode)


def paint(value, color):
    if active() and _active.color_mode == "mono":
        return f"\033[7m{value}\033[0m" if color == BLUE else value
    if accessibility.light():
        return f"\033[{_light_code(color)}m{value}\033[0m"
    if active() and _active.color_mode == "16":
        if color.startswith(PANEL):
            color = "100;97"
        elif color == BLUE:
            color = "104;97"
        elif color.startswith("38;5;"):
            color = {GRAY: "90", "38;5;223": "93", "38;5;117": "96"}.get(color, "95")
    return f"\033[{color}m{value}\033[0m"


def aspect_ratio(size):
    try:
        raw = fcntl.ioctl(sys.stdin.fileno(), termios.TIOCGWINSZ, b"\0" * 8)
        rows, columns, x, y = struct.unpack("HHHH", raw)
        ratio = y * columns / (x * rows)
        if (columns, rows) == tuple(size) and 1.25 <= ratio <= 3:
            return round(ratio, 3)
    except (OSError, ValueError, ZeroDivisionError, AttributeError):
        pass
    return 2.04


def at(row, column=1):
    return f"\033[{row};{column}H"


def remote(front):
    """Send questions and long reviews to an editor instead of a terminal."""
    global _remote
    _remote = front


def line_input(question):
    if _remote:
        return _remote.ask(question, False)
    return input(accessibility.question(question))


@contextmanager
def interactive():
    global _active
    terminal = sys.stdin.isatty() and sys.stdout.isatty()
    if terminal:
        from continuum_code.terminal.preferences import global_options

        options = global_options()
        accessibility.configure(options)
        if accessibility.start_reader(options):
            output = accessibility.ReaderOutput(sys.stdout)
            with redirect_stdout(output):
                try:
                    yield
                finally:
                    output.flush()
            return
    if (
        not terminal
        or os.getenv("TERM") == "dumb"
        or os.getenv("NO_COLOR")
        or os.getenv("CONTINUUM_SIMPLE")
        or shutil.get_terminal_size().lines < 9
        or shutil.get_terminal_size().columns < 24
    ):
        yield
        return

    def terminate(signum, frame):
        raise SystemExit(128 + signum)

    _active = Composer(accessibility.adapt(options))
    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        emit("\033[?1049h\033[H\033[2J")
        with redirect_stdout(SessionOutput(_active, sys.stdout, _output)):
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
            emit(
                "\033[?1004l\033[?1006l\033[?1000l\033[?2004l\033[0m\033[r\033[?7h\033[?25h\033[?1049l"
            )
        finally:
            _active = None


@contextmanager
def keys():
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    try:
        # Do not let the line discipline cut a UTF-8 glyph or CSI in half on
        # Ctrl+C. Discard only unread keystrokes when cancelling a prompt.
        mode = termios.tcgetattr(fd)
        tty.cfmakecbreak(mode)
        mode[0] &= ~termios.ICRNL  # Keep Return (CR) distinct from Ctrl+J (LF).
        mode[3] |= termios.NOFLSH
        termios.tcsetattr(fd, termios.TCSANOW, mode)
        # Ask for focus reports only while a full-screen key reader owns stdin.
        emit("\033[?2004h\033[?1000h\033[?1006h\033[?1004h")
        yield fd
    except KeyboardInterrupt:
        termios.tcflush(fd, termios.TCIFLUSH)
        raise
    finally:
        # On Linux a closed window has no settings left to restore.
        with suppress(termios.error):
            termios.tcsetattr(fd, termios.TCSANOW, previous)
        emit("\033[?1004l\033[?1006l\033[?1000l\033[?2004l")


def discard_input(fd):
    """Drop everything typed before an approval appears, including a whole paste."""
    deadline = time.monotonic() + 1
    while True:
        termios.tcflush(fd, termios.TCIFLUSH)
        # A paste arrives in pieces. Its tail must not answer the question.
        if not select.select([fd], [], [], 0.05)[0] or time.monotonic() >= deadline:
            break
    termios.tcflush(fd, termios.TCIFLUSH)


def key(fd, decoder, *, pasting=False):
    chunk = os.read(fd, 1)
    if not chunk:
        raise EOFError
    if chunk == b"\x1b":
        while len(chunk) < 40 and select.select([fd], [], [], 0.025)[0]:
            more = os.read(fd, 1)
            if not more:
                raise EOFError
            if chunk == b"\x1b" and more in (b"\r", b"\n"):
                break
            chunk += more
            if len(chunk) > 2 and (chunk[-1:] in b"~ABCDHF" or chunk[-1:].isalpha()):
                break
    if chunk in (b"\x1b[I", b"\x1b[O"):
        # Pasted control sequences cannot suspend the UI. Leave partial UTF-8
        # bytes in the decoder until the rest of the glyph arrives.
        if _active is not None and not pasting:
            _active.set_focused(chunk == b"\x1b[I")
        return ""
    if chunk == b"\x1b[M":
        # Older emulators can accept button tracking but ignore SGR encoding.
        # Consume all three X10 bytes so coordinates never enter a draft.
        while len(chunk) < 6 and select.select([fd], [], [], 0.025)[0]:
            more = os.read(fd, 6 - len(chunk))
            if not more:
                raise EOFError
            chunk += more
        return (
            {96: "wheel-up", 97: "wheel-down"}.get(chunk[3], "")
            if len(chunk) == 6
            else ""
        )
    if chunk.startswith(b"\x1b[<"):
        if chunk.endswith(b"M"):
            if chunk.startswith(b"\x1b[<64;"):
                return "wheel-up"
            if chunk.startswith(b"\x1b[<65;"):
                return "wheel-down"
        return ""
    return decoder.decode(chunk)


def navigation_key(k):
    return {"wheel-up": "\033[A", "wheel-down": "\033[B"}.get(k, k)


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


MAX_DRAFT = 32000


class Composer:
    def __init__(self, options=None):
        self.text = ""
        self.pos = 0
        self.dropped = 0
        self.previous = []
        self.menu = 0
        self.dismiss = False
        self.filled = None
        self.paste = False
        self.size = None
        self.mark = None
        self.header = 0
        self.intro = 0
        self._blurred_at = None
        self.last_menu = 0
        self.session = None
        self.started = None
        self.options = (options or DEFAULTS).copy()
        self._engine = None
        self.meter = Monitor()
        self.stage = Stage.BOOT
        self.from_welcome = False
        self.notice = ""
        self.chat_label = ""
        self.full = False
        self.cursor = 3
        self.compact = False
        self.margin = 0
        self.label = ""
        self.log = Transcript()
        self.transition_start = None
        self.inset = 0
        self.aspect = 2.04
        self.lines = {}
        self.badge = None
        self.decoder = codecs.getincrementaldecoder("utf8")("replace")
        self.vim = accessibility.Vim()

    @property
    def color_mode(self):
        return self._engine.mode if self._engine else depth(self.options["color"])

    @property
    def engine(self):
        if self._engine is None:
            self.engine = Engine(self.options)
            if self.options.get("cinematic"):
                self._engine.reveal(time.monotonic(), opening=True)
        return self._engine

    @engine.setter
    def engine(self, engine):
        self._engine = engine
        if not self.focused:
            engine.set_focused(False)

    @property
    def focused(self):
        return self._blurred_at is None

    def set_focused(self, focused):
        """Pause visual clocks only. Work and approval timers use real time."""
        if self.focused == focused:
            return
        now = time.monotonic()
        if focused:
            if self.transition_start is not None:
                self.transition_start = now - max(
                    0, self._blurred_at - self.transition_start
                )
            if self.intro:
                self.intro = now - max(0, self._blurred_at - self.intro)
            self._blurred_at = None
        else:
            self._blurred_at = now
        if self._engine is not None:
            self._engine.set_focused(focused)

    def resize(self):
        size = shutil.get_terminal_size()
        if size == self.size:
            return
        if self.size and active() and self is current():
            # Some emulators reflow the previous screen before delivering SIGWINCH.
            # Clear only this alternate viewport, once per actual size change.
            frame(at(1) + backdrop(self.color_mode) + "\033[2J\033[0m")
        self.size = size
        self.width = max(1, size.columns)
        self.bottom = max(1, size.lines - 5)
        self.aspect = aspect_ratio(size)
        self.last_menu = 0
        self.badge = None
        self.inset = sky_ui.header_height(self.width, self.bottom, self.options)
        if self._engine:
            self._engine.clear()

    @property
    def text_width(self):
        w = self.width
        if (
            w >= 110
            and self.cosmic
            and self.options["universe"]
            and self.options["conversation"]
            and not self.options["focus"]
        ):
            return max(75, int(w * 0.62))
        return max(2, w - 5)

    def conversation(self, menu=0, *, force=False):
        """Own the entire transcript rectangle. Modal input clips the bottom."""
        engine = self.engine
        if engine.react.state == "STREAMING":
            return ""
        state = engine.react.state
        if state in (
            "ERROR",
            "CANCELLED",
            "SUCCESS",
        ) and time.monotonic() - engine.react.since > (
            2.6 if state == "ERROR" else 0.95
        ):
            engine.react.set("IDLE")
            state = "IDLE"
            self.label = ""
        w = self.width
        height = self.bottom - max(0, menu - 1)
        header = 3 if height >= 8 else 1
        available = max(1, height - header)
        self.log.layout(self.text_width, available)
        panel = ""
        if header == 3 and w >= 64 and self.options.get("monitor", True):
            tokens, speed = observations.latest()
            panel = self.meter.sample()
            if tokens is not None:
                panel += f"   {tokens} tok"
            if speed is not None:
                panel += f"   {speed:.1f} tok/s"
            if observations.active():
                panel += f"   [{observations.active()} active]"
        badge = (
            panel,
            state,
            self.label,
            self.log.version,
            self.log.offset,
            w,
            height,
            getattr(self.session, "mode_label", self.session.mode),
        )
        if self.badge != badge:
            self.badge = badge
            self.lines = {}

            def row(index, text, tint):
                if index >= height:
                    return
                text = fit(text, w)
                span = min(w, cells(text) + 2)
                self.lines[index] = (span, text + " " * (span - cells(text)), tint)

            color = {
                "ERROR": "ff8969",
                "THINKING": "ffc777",
                "EXECUTING": "74beff",
                "WAITING FOR APPROVAL": "ffbb65",
                "SUCCESS": "a1efc7",
            }.get(state, "cf9fff")
            scroll = (
                t("  /  {offset} lines up", offset=self.log.offset)
                if self.log.offset
                else ""
            )
            if header == 3:
                row(
                    0,
                    f"  PATCHDAWN  v{VERSION} / {getattr(self.session, 'mode_label', self.session.mode)}"
                    + scroll,
                    MUTED,
                )
            row(
                1 if header == 3 else 0,
                f"  {state}  {self.label}" + (scroll if header == 1 else ""),
                color,
            )
            if panel:
                row(2, "  " + panel, "87caca")
            for i, (text, tint) in enumerate(self.log.visible(), header):
                if text:
                    row(i, "  " + text, tint)
        return engine.draw(
            1,
            1,
            w,
            self.bottom,
            chat=True,
            lines=self.lines,
            transition_start=self.transition_start,
            inset=self.inset,
            aspect=self.aspect,
            clip=(0, self.bottom - height),
            force=force,
        )

    def choices(self):
        if self.dismiss or not self.text.startswith("/"):
            return []
        return discovery.choices(self.commands, self.text)

    def menu_hint(self, items):
        if items:
            selected = items[self.menu % len(items)]
            verb = "run" if self.text in ("/", selected) else "fill"
            place = t(
                " {value}/{items}  Enter to {verb}",
                value=self.menu % len(items) + 1,
                items=len(items),
                verb=t(verb),
            )
            if " " in self.text:
                example = discovery.example(selected)
                shown = (
                    t(" · Example {example}", example=example)
                    if example not in ("", selected)
                    else ""
                )
                return place + shown + t(" · ↑↓ move · Esc close")
            return place + t(" · ↑↓ move · Tab fill · Esc close · Or say what you want")
        if self.dismiss and (
            self.text in self.commands
            or self.text == self.filled
            and not self.text.endswith(" ")
        ):
            return t(" Enter to run · Ctrl+U to clear")
        waiting = self.text == self.filled and self.text.endswith(" ")
        if self.text.startswith("/") and (waiting or not self.dismiss):
            name, space, rest = self.text.partition(" ")
            asks = name == "/help" and " " in rest.strip()
            if asks or name not in self.commands and name != "/proyecto":
                if discovery.elsewhere(self.commands, rest if asks else self.text):
                    return " " + discovery.NEEDS_PROJECT
                return t(" No match · Try other words, /help or Ctrl+U to clear")
            if space and name in discovery.EXAMPLES:
                return " Try " + discovery.EXAMPLES[name]
        return ""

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
        return self.engine.draw(
            1,
            1,
            self.width,
            self.bottom,
            inset=self.header,
            aspect=self.aspect,
            clip=(self.header, max(0, menu - 1)),
        )

    def refresh_delay(self, limit):
        """Wait for input until the next scene frame or the resize poll."""
        if (
            not self.focused
            or self.tiny
            or not self.cosmic
            or not self.engine.motion
            or self.engine.react.state == "STREAMING"
            or self.options["pause_busy"]
            and self.engine.react.state in ("THINKING", "EXECUTING")
            or not self.full
            and not (
                self.compact and self.options["universe"] and not self.options["focus"]
            )
        ):
            return limit
        return max(0.005, min(limit, self.engine.due - time.monotonic()))

    def tick(self):
        if not self.focused or self.engine.react.state == "STREAMING" or self.tiny:
            return
        if self.full:
            delta = self.scene(self.last_menu)
        elif self.compact:
            delta = self.conversation(self.last_menu)
        elif self.mark:
            delta = self.watermark(True)
        else:
            return
        if delta:
            frame("\033[?25l" + delta + at(self.bottom + 3, self.cursor) + "\033[?25h")

    @property
    def tiny(self):
        return self.size is not None and (self.width < 24 or self.size.lines < 9)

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
            elapsed = (
                time.monotonic() if self.focused else self._blurred_at
            ) - self.intro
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
        if self.tiny:
            frame(at(1) + "\033[2J" + fit(t("Enlarge terminal"), self.width))
            return
        s = self.session
        h, w = self.bottom, self.width
        items = [] if working else self.choices()
        count = min(len(items), 8, max(0, h - 3))
        if self.full:
            count = min(count, h - self.header + 1)
        self.menu %= max(1, len(items))
        start = max(0, self.menu - count + 1)
        seq = "\033[?25l"
        mode = self.engine.mode
        bg = backdrop(mode)
        if self.compact:
            seq += self.conversation(count)
        elif self.full:
            seq += self.scene(count)
        else:
            seq += self.watermark(
                not working and not items and not self.text and not s.history
            )
            for j in range(count, self.last_menu):
                seq += at(h + 1 - j) + "\033[2K"
        self.last_menu = count
        hint = self.notice if self.full else ""
        if working:
            elapsed = time.monotonic() - self.started
            active_calls = observations.active()
            phase = t("writing") if observations.writing() else t("reading")
            requests = f" · {active_calls} {phase}" if active_calls else ""
            phase_label = {
                "THINKING": t("Thinking"),
                "EXECUTING": t("Running tool"),
                "STREAMING": t("Writing"),
            }.get(self.engine.react.state, t("Preparing"))
            hint = t(
                "  Working · {phase_label} · {label}{requests} · {elapsed} s · Esc to interrupt",
                phase_label=phase_label,
                label=self.label,
                requests=requests,
                elapsed=int(elapsed),
            )
            if getattr(s, "task_id", None):
                hint += t(" · /pause · /cancel")
        elif self.compact and self.log.maximum:
            hint = t(
                "  PgUp / PgDn · {offset} lines above latest · Ctrl+End to return",
                offset=self.log.offset,
            )
        if self.dropped and not working:
            hint = t(
                "  Draft limit reached · {dropped:,} characters left out",
                dropped=self.dropped,
            )
        if not working and not count and not self.paste:
            hint = self.menu_hint(()) or hint
            if self.vim.normal:
                hint = t("  NORMAL · i to type · Enter to send")
        if not count:
            hint = fit(hint, w)
            seq += (
                at(h + 1)
                + bg
                + sky_ui.tint(hint + " " * (w - cells(hint)), "cab1ef", mode)
                + "\033[0m"
            )
        gap = max([13, *map(len, items)]) + 2 if items else 0
        for i, item in enumerate(items[start : start + count]):
            label = item.ljust(gap) + discovery.describe(self.commands, item)
            label = fit(label, w - 2)
            selected = start + i == self.menu
            seq += (
                at(h + 2 - count + i)
                + bg
                + paint(
                    ("› " if selected else "  ") + label + " " * (w - 2 - cells(label)),
                    BLUE if selected else GRAY,
                )
                + "\033[0m"
            )
        # One cell per character keeps the cursor aligned with the real text.
        shown = self.text.replace("\n", "|" if self.options["ascii"] else "↵")
        shown = shown.replace("\t", " ")
        left = shown[: self.pos]
        boxed = self.cosmic and w >= 36
        space = w - 6 if boxed else w - 3
        if cells(left) > space:
            left = left[-(space - 1) :]
            while cells(left) > space - 1:
                left = left[1:]
            left = ("<" if self.options["ascii"] else "…") + left
        visible = fit(left + shown[self.pos :], space)
        if boxed:
            seq += sky_ui.dock(self, visible)
        else:
            bar = "› " + (visible if self.text else message_hint(w - 2))
            for y, line in enumerate(("", bar, ""), h + 2):
                seq += at(y) + paint(line + " " * (w - cells(line)), PANEL)
        meter = fit(t("~{percent}% context", percent=self.percent), w - 1)
        access = getattr(s, "mode_label", s.mode)
        profile = getattr(s, "profile", None)
        if profile and not profile.chat and profile.scope:
            access = profile.name + " / " + access
        if count:
            meta = fit(self.menu_hint(items), w - 1)
            meter = ""
        else:
            parts = [] if self.full else [str(s.model)]
            if not profile or not profile.chat:
                parts.append(s.root.name)
            info = " " + " · ".join([*parts, access])
            room = w - len(meter) - 2
            if self.chat_label:
                label = fit(self.chat_label, min(30, max(8, room // 2)))
                if cells(info) + cells(label) + 3 > room:
                    info = f" {access}"
                info += " · " + label
            meta = fit(info, room)
        seq += (
            at(h + 5)
            + bg
            + sky_ui.tint(
                meta + " " * (w - cells(meta) - len(meter) - 1) + meter + " ",
                "a692ba",
                mode,
            )
            + "\033[0m"
        )
        self.cursor = (5 if boxed else 3) + cells(left)
        frame(seq + at(h + 3, self.cursor) + "\033[?25h")

    def edit(self, k, working=False):
        if not k:
            return
        if self.compact and not self.paste and self.log.scroll(k):
            return
        if k in ("wheel-up", "wheel-down"):
            return

        if self.options.get("vim") and not self.paste and not working:
            if k == "\x1b" and not self.vim.normal and not self.choices():
                return self.vim.leave_insert(self)
            if self.vim.normal:
                if k in ("j", "k"):
                    k = "\x1b[B" if k == "j" else "\x1b[A"
                elif k and k.isprintable():
                    return self.vim.press(self, k)
        if (
            k == "\x07"
            and not self.paste
            and not self.text
            and not working
            and self.options.get("shortcut", True)
        ):
            self.text = "/settings"
            return True
        if k == "\n" and not self.paste:
            k = "\n" if self.text.startswith("/") else "insert-line"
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
                self.dropped = 0
                self.pos = len(self.text)
            return
        elif (
            k in ("\t", "\r", "\n")
            and self.choices()
            and not working
            and not self.paste
        ):
            items = self.choices()
            selected = items[self.menu % len(items)]
            # Never turn a typo or a partial name into an action on first Enter.
            run = k != "\t" and self.text in ("/", selected)
            self.text = self.filled = selected
            self.pos = len(self.text)
            self.dismiss = True
            return run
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
        elif k and (
            k == "insert-line"
            or k.isprintable()
            or self.paste
            and k in ("\r", "\n", "\t")
        ):
            if len(self.text) < MAX_DRAFT:
                self.text = (
                    self.text[: self.pos]
                    + ("\n" if k in ("\r", "insert-line") else k)
                    + self.text[self.pos :]
                )
                self.pos += 1
            else:
                self.dropped += 1
        if not self.text:
            self.dropped = 0
        self.dismiss = False
        self.menu = 0

    def prompt(self, session, percent, commands, complete):
        if session.root != getattr(
            self, "root", None
        ) or session.history is not getattr(self, "history", None):
            self.previous = []
            self.text = ""
            self.pos = self.dropped = 0
        self.history = session.history
        self.root = session.root
        self.session = session
        if self.full and getattr(self, "percent", None) != percent:
            self.percent = percent
            welcome(session, commands)
        self.percent = percent
        self.commands = commands
        # Resolve the title once per prompt, never on animation frames or keystrokes.
        self.chat_label = ""
        if session.store.id is not None:
            self.chat_label = f"#{session.store.id} " + (
                session.store.title() or "/rename"
            )
        self.complete = complete
        self.index = len(self.previous)
        self.original = self.text
        self.vim.reset()
        self.resize()
        with keys() as fd:
            while True:
                self.draw()
                while True:
                    wait = self.refresh_delay(0.1)
                    if select.select([fd], [], [], wait)[0]:
                        break
                    if self.size != shutil.get_terminal_size():
                        if self.header:
                            welcome(session, commands)
                        self.draw()
                    else:
                        self.tick()
                while True:
                    if self.edit(key(fd, self.decoder, pasting=self.paste)):
                        line = self.text.strip()
                        if line.startswith("/"):
                            # Commands take one line. A pasted break is a space.
                            line = re.sub(r"[\n\t]", " ", line)
                        elif "\n" in line:
                            # Keep the indentation of the first pasted line.
                            line = re.sub(r"\A(?:[ \t]*\n)+", "", self.text).rstrip()
                        if line:
                            if line.partition(" ")[0] != "/btw":
                                self.previous = (self.previous + [line])[-100:]
                            self.log.offset = 0
                        self.text = ""
                        self.pos = self.menu = self.dropped = 0
                        self.dismiss = False
                        self.started = time.monotonic()
                        return line
                    if not select.select([fd], [], [], 0)[0]:
                        break


def prompt(session, percent, commands, complete):
    return _active.prompt(session, percent, commands, complete)


def message(text):
    if active():
        _active.log.write("› " + text + "\n\n")
        _active.draw()


def event(state, label=""):
    if active():
        _active.label = label
        _active.engine.react.set(state)
        _active.engine.due = 0


@contextmanager
def output_stream():
    """Serialize a response write, whether one complete reply or multiple chunks."""
    with _output, accessibility.exact():
        event("STREAMING")
        try:
            yield
        finally:
            event("IDLE")


def ask(question, *, approval=False, pager=False):
    """Cbreak input keeps the question pinned while the user reviews the log."""
    ui = _active
    if _remote:
        return _remote.ask(question, approval)
    if not ui or not ui.compact:
        if approval and sys.stdin.isatty():
            discard_input(sys.stdin.fileno())
        return line_input(question)
    if approval:
        event("WAITING FOR APPROVAL")
    text = ""
    pasting = False
    recorded = False
    try:
        with keys() as fd:
            if approval:
                discard_input(fd)
                # The discarded keys may include the end of a paste or half a glyph.
                ui.paste = False
                ui.decoder.reset()
            while True:
                ui.resize()
                w = ui.width
                if ui.tiny:
                    frame(at(1) + "\033[2J" + fit(t("Enlarge terminal"), w))
                else:
                    lines = [
                        part
                        for line in question.split("\n")
                        for part in wrap(line, w - 3)
                    ]
                    if len(lines) > ui.bottom:
                        # Keep the complete question reviewable even in a narrow TTY.
                        if not recorded:
                            ui.log.write(question + "\n")
                            recorded = True
                        lines = [fit(t("PgUp to review full prompt"), w - 3), lines[-1]]
                    height = min(max(5, len(lines) + 2), ui.bottom + 2)
                    top = ui.bottom + 6 - height
                    seq = ui.conversation(max(0, height - 4))
                    mode = ui.engine.mode
                    for i, line in enumerate(
                        (lines + [""] * max(0, height - 2 - len(lines)))[
                            -(height - 2) :
                        ]
                    ):
                        seq += (
                            at(top + i)
                            + backdrop(mode)
                            + sky_ui.tint(
                                "  " + line + " " * (w - 2 - cells(line)),
                                "ffca78",
                                mode,
                            )
                        )
                    visible = fit(text, w - 5)
                    seq += (
                        at(ui.bottom + 4)
                        + backdrop(mode)
                        + sky_ui.tint(
                            "› " + visible + " " * (w - 2 - cells(visible)),
                            "fff3ff",
                            mode,
                        )
                    )
                    hint = fit(t("  PgUp / PgDn to review · Esc to cancel"), w)
                    frame(
                        seq
                        + at(ui.bottom + 5)
                        + sky_ui.tint(hint.ljust(w), "bb9cda", mode)
                        + "\033[0m"
                        + at(ui.bottom + 4, 3 + cells(visible))
                    )
                while not select.select([fd], [], [], ui.refresh_delay(0.09))[0]:
                    if ui.size != shutil.get_terminal_size():
                        break
                    if ui.focused and not ui.tiny:
                        delta = ui.conversation(max(0, height - 4))
                        if delta:
                            frame(delta + at(ui.bottom + 4, 3 + cells(visible)))
                else:
                    k = key(fd, ui.decoder, pasting=pasting)
                    if k in ("\033[200~", "\033[201~"):
                        pasting = k.endswith("200~")
                    elif pasting:
                        if (
                            not approval
                            and not pager
                            and k.isprintable()
                            and len(text) < 4096
                        ):
                            text += k
                    elif k in ("\033", "\x04") or pager and k == "q":
                        raise KeyboardInterrupt
                    elif ui.tiny or ui.log.scroll(k):
                        continue
                    elif k in ("\r", "\n") or pager and k == " ":
                        ui.log.offset = 0
                        if not pager:
                            ui.log.write(("› " if recorded else question) + text + "\n")
                        return text
                    elif k in ("\b", "\x7f"):
                        text = text[:-1]
                    elif k == "\x15":
                        text = ""
                    elif not pager and k.isprintable() and len(text) < 4096:
                        text += k
                    continue
    finally:
        if approval:
            event("IDLE")
        ui.engine.invalidate()


class _Capture(io.StringIO):
    def isatty(self):
        return True


class StartMenu:
    """A startup menu that owns the screen and follows the window size.

    A blocking input() cannot redraw, so the terminal would reflow the old menu.
    """

    def __init__(self, draw, question):
        self.draw = draw
        self.question = question
        self.text = ""
        self.pos = 0
        self.size = None

    def paint(self):
        """Draw the whole screen in one write, only when its size changed."""
        size = shutil.get_terminal_size()
        if size == self.size:
            return
        self.size = size
        with redirect_stdout(_Capture()) as output:
            self.draw()
        lines = output.getvalue().replace(CLEAR, "").rstrip("\n").split("\n")
        # The options and the prompt matter more than the banner.
        lines = lines[-max(1, size.lines - 1) :]
        frame(
            "\033[r"
            + at(1)
            + "".join(line + "\033[0m\033[K\r\n" for line in lines)
            # Clear first. The cursor may rest in the middle of the draft.
            + "\033[J"
            + self._line()
        )

    def _line(self):
        room = max(1, self.size.columns - cells(self.question) - 1)
        start = 0
        while cells(self.text[start : self.pos]) > room:
            start += 1
        end = len(self.text)
        while end > self.pos and cells(self.text[start:end]) > room:
            end -= 1
        column = cells(self.question + self.text[start : self.pos])
        return (
            f"\r{self.question}{self.text[start:end]}\033[K"
            + f"\r\033[{max(1, min(column, self.size.columns - 1))}C"
        )

    def ask(self):
        if not active():
            self.draw()
            return line_input(self.question)
        paste = False
        with keys() as fd:
            # Nothing scrolls here. Leave the mouse to the terminal.
            emit("\033[?1006l\033[?1000l")
            while True:
                self.paint()
                if not select.select([fd], [], [], 0.05)[0]:
                    continue
                k = key(fd, _active.decoder, pasting=paste)
                if k in ("\033[200~", "\033[201~"):
                    paste = k.endswith("200~")
                elif k in ("\r", "\n"):
                    if not paste:
                        emit("\r\n")
                        return self.text
                elif k == "\x04":
                    if not self.text:
                        raise EOFError
                elif self._edit(k):
                    frame(self._line())

    def _edit(self, k):
        if k in ("\x7f", "\b"):
            if self.pos:
                self.text = self.text[: self.pos - 1] + self.text[self.pos :]
                self.pos -= 1
        elif k == "\x15":
            self.text, self.pos = self.text[self.pos :], 0
        elif k == "\033[D":
            self.pos = max(0, self.pos - 1)
        elif k == "\033[C":
            self.pos = min(len(self.text), self.pos + 1)
        elif k in ("\x01", "\033[H"):
            self.pos = 0
        elif k in ("\x05", "\033[F"):
            self.pos = len(self.text)
        elif k and len(k) == 1 and k.isprintable() and len(self.text) < 4096:
            self.text = self.text[: self.pos] + k + self.text[self.pos :]
            self.pos += 1
        else:
            return False
        return True

    @contextmanager
    def waiting(self):
        """Keep following the size while another window, such as Finder, is open."""
        if not active():
            yield
            return
        done = threading.Event()

        def follow():
            while not done.wait(0.05):
                self.paint()

        watcher = threading.Thread(target=follow, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            done.set()
            watcher.join()


def approval(question):
    accessibility.alert("answer")
    answer = ask(question, approval=True)
    allowed = answer.strip().lower() in ("y", "yes", "s", "si", "sí")
    activity.note("approved" if allowed else "declined")
    return answer


@contextmanager
def working(tool=""):
    if tool:
        activity.note(tool)
    ui = _active
    if (
        ui is None
        or ui.session is None
        or ui.started is None
        or threading.current_thread() != threading.main_thread()
    ):
        yield
        return
    event(
        "EXECUTING" if tool else "THINKING",
        tool or activity.current_role() or ui.session.model.provider,
    )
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
                if (
                    select.select([fd], [], [], ui.refresh_delay(0.06))[0]
                    and not done.is_set()
                ):
                    changed = True
                    try:
                        k = key(fd, ui.decoder, pasting=ui.paste)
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

        watcher = threading.Thread(target=monitor, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            done.set()
            watcher.join()
            event("IDLE")


def welcome(session, commands, hints=True):
    from continuum_code.terminal.terminal_ui import Terminal

    if not active():
        return
    fresh = hints and not session.history
    stage(Stage.WELCOME if fresh else Stage.ACTIVE_SESSION)
    ui = _active
    ui.compact = not fresh
    if not fresh or ui.session is not session or ui.log.source is not session.history:
        ui.notice = ""
    ui.resize()
    ui.log.bind(session.history)
    ui.session = session
    ui.badge = None
    ui.commands = commands
    ui.last_menu = 0
    ui.mark = None
    ui.transition_start = time.monotonic() if ui.full and not fresh else None
    ui.full = fresh and ui.cosmic
    if ui.full:
        ui.engine.invalidate()
        layout, ui.header = sky_ui.header(
            ui.width,
            ui.bottom,
            session.model,
            getattr(ui, "percent", None),
            ui.engine.mode,
            ui.options["ascii"],
            ui.options["theme"],
            options=ui.options,
        )
        frame(at(1) + layout)
        return
    if ui.compact:
        ui.header = 0
        ui.engine.invalidate()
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
            print(paint(t("\n  Describe a task or try a command.\n"), GRAY))
            rows += 3
        if getattr(getattr(session, "profile", None), "chat", False):
            names = ("/profile", "/chats", "/model", "/help")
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
                        t(
                            "  /resume        Resume the last session · /chats to browse"
                        ),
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
    if _remote:
        return _remote.details(lines)
    if not active():
        with accessibility.exact():
            for line in lines:
                print(line)
        return
    ui = _active
    ui.resize()
    used = 0
    for line in lines:
        for part in line.expandtabs(4).split("\n"):
            # The same cell width governs both the pager and the viewport.
            for piece in wrap(part, ui.text_width):
                if used >= max(1, ui.bottom - 3 - ui.margin):
                    ask(t("  Space to continue · Esc to cancel"), pager=True)
                    ui.resize()
                    used = 0
                print(piece)
                used += 1


class OtherProfile:
    """The person asked to look for the same words in a profile they will choose."""

    def __init__(self, query):
        self.query = query


CHAT_LISTS = {
    "": ("Saved chats", "all"),
    "favorites": ("Favorite chats", "favorites"),
    "pending": ("Pending chats", "pending"),
    "archived": ("Archived chats", "archived"),
}


MARK_NOTES = {
    "favorite": ("Removed from favorites", "Favorite"),
    "archived": ("Back in your chats", "Archived, not deleted · Tab shows archived"),
}


@dataclass
class ChatFilter:
    """What the picker lists. Every change starts again from the first chat."""

    query: str = ""
    show: str = ""
    period: str = ""
    model: str = ""

    @property
    def narrowed(self):
        return bool(self.show or self.period or self.model)

    def title(self):
        parts = [t(CHAT_LISTS[self.show][0])]
        if self.period:
            parts.append(t(chat_library.PERIOD_NAMES[self.period]))
        if self.model:
            parts.append(self.model.rpartition("/")[2])
        return " · ".join(parts)

    def rows(self, store, offset=0, limit=None):
        return store.chat_rows(
            self.query,
            offset=offset,
            limit=limit,
            show=self.show,
            since=chat_library.since(self.period),
            model=self.model,
        )


def following(values, current):
    values = tuple(values)
    return values[(values.index(current) + 1) % len(values)] if values else current


def empty_choices(shown, archived=0):
    """What to do when nothing matches. Nothing here looks inside other profiles."""
    if shown.query:
        yield "clear", t("Clear the search and show every chat here")
    if archived:
        chats = (
            t("1 archived chat")
            if archived == 1
            else t("{archived} archived chats", archived=archived)
        )
        yield "archived", t("Look at {chats} that match", chats=chats)
    if shown.narrowed:
        yield (
            "all",
            t("Include chats without pending changes")
            if shown.show == "pending"
            else t("Remove the filters"),
        )
    if not shown.query and not shown.narrowed:
        yield "close", t("Go back and write a message to start a chat")
    yield "profile", t("Choose another profile to look in")


def empty_message(shown, options):
    if shown.query:
        return t("No matches") + (
            t(" in titles or your own messages here")
            if options
            else t(" · Ctrl+U clears search")
        )
    if shown.period or shown.model:
        return t("No chats with these filters")
    if shown.show == "favorites":
        return t("No favorites yet · Ctrl+F keeps a chat at hand")
    if shown.show == "archived":
        return t("No archived chats")
    if shown.show == "pending":
        return t("No pending chats") + ("" if options else t(" · Tab shows more"))
    return t("No saved chats here") + ("" if options else t(" · Esc to start a chat"))


def chat_hint(shown, options, width, views=chat_library.VIEWS):
    """Offer the longest line that fits. /help chats explains every key."""
    if options:
        return t("↑↓ select · Enter choose · Esc close")
    tab = "Tab " + t(CHAT_LISTS[following(views, shown.show)][1])
    star = t("Ctrl+F favorite")
    box = "Ctrl+A " + (t("bring back") if shown.show == "archived" else t("archive"))
    more = t("Ctrl+T date · Ctrl+L model")
    clear = t(" · Ctrl+U clear") if shown.query else ""
    for text in (
        t(
            "↑↓ select · Enter open · Esc close · {tab} · {star} · {box} · {more}{clear}",
            tab=tab,
            star=star,
            box=box,
            more=more,
            clear=clear,
        ),
        t(
            "↑↓ Enter Esc · {tab} · {star} · {box} · {more}{clear}",
            tab=tab,
            star=star,
            box=box,
            more=more,
            clear=clear,
        ),
        t(
            "Enter open · Esc close · {tab} · {star} · {box}",
            tab=tab,
            star=star,
            box=box,
        ),
        t("Enter open · {tab} · /help chats", tab=tab),
    ):
        if cells(text) + 2 <= width:
            return text
    return t("↑↓  Enter  Esc  Tab filter")


def chat_lines(
    rows,
    width,
    selected,
    shown,
    offset,
    more,
    scope="",
    options=(),
    note="",
    views=chat_library.VIEWS,
):
    title, query = shown.title(), shown.query
    page = (
        f" · {offset + 1}–{offset + len(rows)}" + ("+" if more else "") if rows else ""
    )
    if scope:
        title += " · " + fit(scope, max(0, width - len(title + page) - 5))
    yield paint(fit("  " + title + page, width), PURPLE)
    prompt = "  Search › "
    # Keep the end of a long filter visible as the user types.
    visible_query = query
    while visible_query and cells(prompt + visible_query + "▏") > width:
        visible_query = visible_query[1:]
    tip = "" if query else t("  Type a title or words you wrote")
    yield fit(prompt + visible_query + "▏" + tip, width)
    if not rows:
        yield paint(fit("  " + empty_message(shown, options), width), GRAY)
        for i, (_, text) in enumerate(options):
            line = fit(("› " if selected == i else "  ") + text, width)
            if selected == i:
                line = paint(line + " " * (width - cells(line)), BLUE)
            yield line
    for i, row in enumerate(rows):
        prefix = ("› " if selected == i else "  ") + f"#{row.number} "
        if width >= 64:
            prefix += row.when + "  "
        if row.favorite:
            prefix += "★ "
        suffix = (" · current" if row.current else "") + (
            " · " + row.status if row.status else ""
        )
        label = fit(row.label, width - cells(prefix + suffix))
        line = fit(prefix + label + suffix, width)
        if selected == i:
            line = paint(line + " " * (width - cells(line)), BLUE)
        yield line
    yield paint(
        fit("  " + (note or chat_hint(shown, options, width, views)), width), GRAY
    )


def chat_scope(session, width):
    """Name the profile and project whose chats are listed."""
    if not session:
        return ""
    profile, wide = session.profile, width >= 64
    scope = (t("Profile ") if wide else "") + profile.name
    if not profile.chat:
        scope += (t(" · Project ") if wide else " / ") + session.root.name
    return scope


def pick_chat(store, query=""):
    """Inline picker. Only Enter opens a chat. Marks never touch the chat itself."""
    ui = _active
    pasting = False
    shown = ChatFilter(query)
    note = ""
    archived = 0
    # A conversation profile never has pending changes.
    views = chat_library.VIEWS
    if ui.session and ui.session.profile.chat:
        views = tuple(name for name in views if name != "pending")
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
                target = (replace(shown), offset, size)
                if loaded != target and not pasting:
                    rows = shown.rows(store, offset, size + 1)
                    archived = 0
                    if not rows and shown.query and shown.show != "archived":
                        archived = len(ChatFilter(shown.query, "archived").rows(store))
                    loaded = target
                if not rows and offset:
                    offset = max(0, offset - size)
                    continue
                visible = rows[:size]
                options = [] if visible else list(empty_choices(shown, archived))
                if len(options) >= size:
                    options = []
                selected = max(0, min(selected, len(visible or options) - 1))
                lines = list(
                    chat_lines(
                        visible,
                        ui.width,
                        selected,
                        shown,
                        offset,
                        len(rows) > size,
                        chat_scope(ui.session, ui.width),
                        options,
                        note,
                        views,
                    )
                )
                frame(
                    "\033[?25l"
                    + at(1)
                    + "\033[J"
                    + "".join(at(i + 1) + line for i, line in enumerate(lines))
                )
                while (
                    not select.select([fd], [], [], 0.15)[0]
                    and ui.size == shutil.get_terminal_size()
                ):
                    pass
                if ui.size != shutil.get_terminal_size():
                    continue
                k = navigation_key(key(fd, decoder, pasting=pasting))
                note = "" if k else note
                if k in ("\033[200~", "\033[201~"):
                    pasting = k == "\033[200~"
                elif k in ("\x1b", "\x04"):
                    return None
                elif k and k.isprintable() and len(shown.query) < 160:
                    shown.query += k
                    selected = offset = 0
                elif pasting:
                    continue
                elif k in ("\r", "\n") and visible:
                    return visible[selected].number
                elif k in ("\r", "\n") and options:
                    choice = options[selected][0]
                    if choice == "close":
                        return None
                    if choice == "profile":
                        return OtherProfile(shown.query)
                    if choice == "clear":
                        shown.query = ""
                    else:
                        shown = ChatFilter(
                            shown.query, "archived" if choice == "archived" else ""
                        )
                    selected = offset = 0
                elif k in ("\x01", "\x06") and visible:
                    number = visible[selected].number
                    mark = "favorite" if k == "\x06" else "archived"
                    on = chat_library.toggle(store, number, mark)
                    note = f"#{number} · {t(MARK_NOTES[mark][on])}"
                    loaded = None
                elif k == "\x14":
                    shown.period = following(chat_library.PERIODS, shown.period)
                    selected = offset = 0
                elif k == "\x0c":
                    names = chat_library.models(store)
                    if not names:
                        note = t("Chats remember their model from version 10.2 on")
                    shown.model = following(("", *names), shown.model)
                    selected = offset = 0
                elif k in ("\x7f", "\b", "\x15", "\t"):
                    if k == "\t":
                        shown.show = following(views, shown.show)
                    else:
                        shown.query = "" if k == "\x15" else shown.query[:-1]
                    selected = offset = 0
                elif k in ("\033[B", "\033[6~"):
                    if selected + 1 < len(visible or options) and k == "\033[B":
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
            ui.engine.invalidate()
            emit("\033[?25h")
