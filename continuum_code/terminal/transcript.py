"""A bounded viewport for native command output. SQLite owns durable history."""

import re
import unicodedata
from collections import deque

from continuum_code.workspace.workspace import clean, redact

SGR = re.compile(r"\x1b\[[0-9;]*m")
TEXT = "e1daee"
USER = "e9bcff"
MUTED = "b7a6d8"


def cells(value):
    return sum(
        0
        if unicodedata.combining(c)
        else 2
        if unicodedata.east_asian_width(c) in "WF"
        else 1
        for c in value
    )


def wrap(line, limit):
    """Preserve indentation and whitespace, including inside code and diffs."""
    if line.isascii():
        for i in range(0, max(1, len(line)), limit):
            yield line[i : i + limit]
        return
    start = used = 0
    for i, c in enumerate(line):
        size = cells(c)
        if used + size > limit:
            yield line[start:i]
            start, used = i, 0
        used += size
    yield line[start:]


class Transcript:
    def __init__(self):
        self.source = None
        self.records = deque()
        self.chars = 0
        self.pending = ""
        self.offset = 0
        self.height = 1
        self.width = 0
        self.rows = deque(maxlen=12000)
        self.dirty = True
        self.version = 0

    def bind(self, history):
        if self.source is history:
            return
        self.__init__()
        self.source = history
        for item in history[-4000:]:
            if item.get("kind") in ("request", "goal_request", "reply"):
                prefix = "› " if item["role"] == "user" else "• "
                self.write(prefix + clean(redact(item["content"])) + "\n")

    def write(self, text):
        if not text:
            return
        text = SGR.sub("", text)
        pieces = (self.pending + text).split("\n")
        self.pending = pieces.pop()[-65536:]
        for line in pieces:
            line = clean(line).expandtabs(4)
            tint = (
                USER
                if line.startswith("› ")
                else "ff9184"
                if line.lstrip().startswith(("×", "-"))
                else "9ae6bd"
                if line.lstrip().startswith(("✓", "+"))
                else TEXT
            )
            self.records.append((line, tint))
            self.chars += len(line)
            while len(self.records) > 4000 or self.chars > 1_000_000:
                self.chars -= len(self.records.popleft()[0])
        self.version += 1
        self.dirty = True

    def layout(self, width, height):
        self.height = max(1, height)
        if self.width == width and not self.dirty:
            self.offset = min(self.offset, self.maximum)
            return
        self.width = width
        self.rows.clear()
        for text, tint in self.records:
            for part in wrap(text, width):
                self.rows.append((part, tint))
        if self.pending:
            for part in wrap(clean(self.pending).expandtabs(4), width):
                self.rows.append((part, TEXT))
        self.offset = min(self.offset, self.maximum)
        self.dirty = False

    @property
    def maximum(self):
        return max(0, len(self.rows) - self.height)

    def scroll(self, key):
        step = max(1, self.height - 2)
        delta = {
            "\x1b[5~": step,
            "\x1b[6~": -step,
            "\x1b[1;5H": self.maximum,
            "\x1b[1;5F": -self.maximum,
            "wheel-up": 3,
            "wheel-down": -3,
        }.get(key)
        if delta is None:
            return False
        self.offset = min(self.maximum, max(0, self.offset + delta))
        return True

    def visible(self):
        start = max(0, len(self.rows) - self.offset - self.height)
        for i in range(start, min(len(self.rows), start + self.height)):
            yield self.rows[i]


class SessionOutput:
    """Route ordinary print calls through the current viewport while in chat."""

    def __init__(self, ui, terminal, lock):
        self.ui, self.terminal, self.lock = ui, terminal, lock

    def __getattr__(self, name):
        return getattr(self.terminal, name)

    def write(self, text):
        with self.lock:
            if self.ui.compact:
                self.ui.log.write(text)
                return len(text)
            if self.ui.full:
                # A pause or interrupt can report a result after the welcome
                # header is painted. Reserve the hint line instead of scrolling.
                if text.strip():
                    self.ui.notice = clean(SGR.sub("", text)).strip()[:500]
                return len(text)
            return self.terminal.write(text)
