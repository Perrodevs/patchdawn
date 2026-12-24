"""Light colors, safer status colors, screen reader text and macOS alerts."""

import os
import re
import subprocess
import sys
import threading
import time
from functools import lru_cache

VALUES = {
    "look": ("dark", "light"),
    "vision": ("standard", "color-safe"),
    "reader": ("auto", "on", "off"),
    "vim": (False, True),
    "notify": (False, True),
}
DEFAULTS = {
    "look": "dark",
    "vision": "standard",
    "reader": "auto",
    "vim": False,
    "notify": False,
}
# Red and green look alike to many people. These pairs also differ in lightness.
# Every state keeps its word, so color never carries the meaning alone.
SAFE = {
    "ff8969": "ff9d3c",
    "ff9184": "ff9d3c",
    "a1efc7": "6cc4ff",
    "9ae6bd": "6cc4ff",
    "ffc777": "f4e85c",
    "ffbb65": "f4e85c",
    "ffca78": "f4e85c",
    "74beff": "e3a8d3",
}
_SAFE = {tuple(bytes.fromhex(a)): tuple(bytes.fromhex(b)) for a, b in SAFE.items()}
PAPER = (248, 246, 252)
# Alerts wait for work that took a while and for another app in front.
ALERT_AFTER = 10
ALERTS = {
    "done": "Finished. The result is ready.",
    "answer": "Waiting for your answer.",
}
_state = {"light": False, "safe": False, "reader": False, "notify": False}
_started = None


def configure(options):
    """Apply display preferences to this process. Return True if colors changed."""
    new = {
        "light": options.get("look") == "light",
        "safe": options.get("vision") == "color-safe",
        "notify": bool(options.get("notify")),
    }
    changed = any(_state[k] != new[k] for k in ("light", "safe"))
    _state.update(new)
    return changed


def light():
    return _state["light"]


def colors():
    """Cache key for anything that depends on these preferences."""
    return _state["light"], _state["safe"]


def adapt(options):
    """World scenes are painted for a dark sky, so light colors leave them out."""
    return options | {"ambient": False} if options.get("look") == "light" else options


# Color ------------------------------------------------------------------------


def _linear(value):
    value /= 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    return sum(w * _linear(c) for w, c in zip((0.2126, 0.7152, 0.0722), color))


def contrast(one, two):
    a, b = sorted((luminance(one), luminance(two)), reverse=True)
    return (a + 0.05) / (b + 0.05)


@lru_cache(maxsize=512)
def _reach(color, target):
    """Keep the hue and move toward black or white until the luminance matches."""
    low, high = 0.0, 1.0
    end = 0 if luminance(color) > target else 255
    for _ in range(12):
        part = (low + high) / 2
        mixed = tuple(c + (end - c) * part for c in color)
        if (luminance(mixed) > target) == (end == 0):
            low = part
        else:
            high = part
    return tuple(round(c + (end - c) * high) for c in color)


def tone(color):
    """Text drawn on the paper that PatchDawn paints itself."""
    if _state["safe"]:
        color = _SAFE.get(tuple(color), color)
    if not _state["light"]:
        return color
    return _reach(tuple(color), 0.02 + 0.09 * (1 - luminance(color)))


def middle(color):
    """Text on the terminal's own background, which could be light or dark."""
    return _reach(tuple(color), 0.18)


def xterm(index):
    if index >= 232:
        return (8 + (index - 232) * 10,) * 3
    steps = (0, 95, 135, 175, 215, 255)
    index -= 16
    return steps[index // 36], steps[index // 6 % 6], steps[index % 6]


# Screen reader ----------------------------------------------------------------


def reader():
    return _state["reader"]


def _voiceover():
    try:
        found = subprocess.run(
            ["/bin/ps", "-axco", "comm"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=2,
            check=False,
        ).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return b"VoiceOver" in found.split(b"\n")


def start_reader(options):
    choice = options.get("reader", "auto")
    _state["reader"] = choice == "on" or choice == "auto" and _voiceover()
    return _state["reader"]


MARKS = {
    "✓": "Done.",
    "×": "Error.",
    "▲": "Warning.",
}
_MARK = re.compile(r"^(\s*)([✓×▲◇↳•›❯∞])\s*")
_SGR = re.compile(r"\x1b\[[0-9;]*m")
_PROMPT = re.compile(r"\s*[›❯>]\s*$")


def spoken(line):
    """Replace marks that a screen reader would spell out or skip."""
    line = _SGR.sub("", line)
    if match := _MARK.match(line):
        word = MARKS.get(match[2], "")
        line = match[1] + (word + " " if word else "") + line[match.end() :]
    return re.sub(r" +· +", ", ", line).replace(" › ", ": ")


def question(text):
    if not _state["reader"]:
        return text
    head, line, last = text.rpartition("\n")
    return head + line + spoken(_PROMPT.sub(": ", last))


class ReaderOutput:
    """Print whole lines without decoration. Code and replies stay exact."""

    def __init__(self, terminal):
        self.terminal = terminal
        self.pending = ""
        self.exact = 0

    def __getattr__(self, name):
        return getattr(self.terminal, name)

    def write(self, text):
        lines = (self.pending + text).split("\n")
        self.pending = lines.pop()
        for line in lines:
            self.terminal.write((line if self.exact else spoken(line)) + "\n")
        return len(text)

    def flush(self):
        if self.pending:
            text, self.pending = self.pending, ""
            self.terminal.write(text if self.exact else spoken(text))
        self.terminal.flush()


class exact:
    """Show code, diffs and replies character by character as they are."""

    def __enter__(self):
        self.output = sys.stdout if isinstance(sys.stdout, ReaderOutput) else None
        if self.output:
            self.output.flush()
            self.output.exact += 1

    def __exit__(self, *_):
        if self.output:
            self.output.flush()
            self.output.exact -= 1


# macOS alerts -----------------------------------------------------------------


def _in_front():
    """Tell whether the terminal app is the one in use, without permissions."""
    mine = os.environ.get("__CFBundleIdentifier", "")
    if not mine:
        return False
    try:
        front = subprocess.run(
            ["/usr/bin/lsappinfo", "front"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=2,
            check=False,
        ).stdout.strip()
        found = subprocess.run(
            ["/usr/bin/lsappinfo", "info", "-only", "bundleid", os.fsdecode(front)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=2,
            check=False,
        ).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return f'"{mine}"'.encode() in found


def _send(kind):
    if _in_front():
        return
    try:
        subprocess.run(
            [
                "/usr/bin/osascript",
                "-e",
                f'display notification "{ALERTS[kind]}" with title "PatchDawn"',
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


def begin():
    global _started
    _started = time.monotonic()


def alert(kind):
    """Fixed words only. No file, project, model or message text leaves the app."""
    global _started
    if (
        not _state["notify"]
        or _started is None
        or time.monotonic() - _started < ALERT_AFTER
    ):
        return None
    # The next alert waits again, so a series of questions sends only one.
    _started = time.monotonic() if kind == "answer" else None
    worker = threading.Thread(target=_send, args=(kind,), daemon=True)
    worker.start()
    return worker


# Vim keys ---------------------------------------------------------------------


def _word(text, pos, step):
    """The start of the next or the previous word."""

    def kind(char):
        return 0 if char.isspace() else 1 if char.isalnum() or char == "_" else 2

    if step > 0:
        start = kind(text[pos]) if pos < len(text) else 0
        while pos < len(text) and kind(text[pos]) == start and start:
            pos += 1
        while pos < len(text) and not kind(text[pos]):
            pos += 1
        return pos
    while pos and not kind(text[pos - 1]):
        pos -= 1
    start = kind(text[pos - 1]) if pos else 0
    while pos and kind(text[pos - 1]) == start:
        pos -= 1
    return pos


class Vim:
    """Normal mode for the message box. Insert mode is the ordinary editor."""

    def __init__(self):
        self.normal = False
        self.waiting = ""
        self.undo = []

    def reset(self):
        self.__init__()

    def leave_insert(self, ui):
        self.normal = True
        self.waiting = ""
        ui.pos = max(0, ui.pos - 1)

    def press(self, ui, k):
        """Handle a printable key in normal mode."""
        text, pos = ui.text, ui.pos
        if self.waiting:
            k, self.waiting = self.waiting + k, ""
        elif k in ("d", "c"):
            self.waiting = k
            return
        line = text.rfind("\n", 0, pos) + 1
        end = text.find("\n", pos)
        end = len(text) if end < 0 else end
        last = max(0, len(text) - 1)
        moves = {
            "h": max(0, pos - 1),
            "l": min(last, pos + 1),
            "0": line,
            "^": line + len(text[line:end]) - len(text[line:end].lstrip()),
            "$": max(line, end - 1),
            "w": min(last, _word(text, pos, 1)),
            "b": _word(text, pos, -1),
        }
        if k in moves:
            ui.pos = moves[k]
            return
        if k == "u":
            if self.undo:
                ui.text, ui.pos = self.undo.pop()
            return
        cuts = {
            "x": (pos, min(len(text), pos + 1)),
            "D": (pos, end),
            "C": (pos, end),
            "dd": (0, len(text))
            if "\n" not in text
            else (line, min(len(text), end + 1)),
            "cc": (line, end),
            "dw": (pos, _word(text, pos, 1)),
            "cw": (pos, _word(text, pos, 1)),
            "db": (_word(text, pos, -1), pos),
            "d$": (pos, end),
            "d0": (line, pos),
        }
        insert = {
            "i": pos,
            "a": min(len(text), pos + 1),
            "I": moves["^"],
            "A": end,
            "/": len(text),
        }
        if k in cuts or k in insert:
            self.undo = [*self.undo[-49:], (text, pos)]
        if k in cuts:
            start, stop = cuts[k]
            ui.text = text[:start] + text[stop:]
            ui.pos = min(start, len(ui.text))
            if k[0].lower() == "c":
                self.normal = False
            else:
                ui.pos = min(ui.pos, max(0, len(ui.text) - 1))
        elif k in insert:
            self.normal = False
            ui.pos = insert[k]
            if k == "/" and not text:
                ui.text, ui.pos = "/", 1
