"""Notes of what really happened during one command, taken where it happens.

The code that asks the person, calls a model or runs a program writes the note. A
model never writes here. `proof` turns the notes into a receipt.
"""

import re
from contextlib import contextmanager
from contextvars import ContextVar

active = ContextVar("witness", default=None)
KINDS = ("answers", "calls", "checks", "runs", "errors")
_LIMIT = 200  # A long plan could note thousands. The count stays exact.


class Notes:
    def __init__(self):
        self.found = {kind: [] for kind in KINDS}
        self.omitted = 0

    def add(self, kind, data):
        if len(self.found[kind]) < _LIMIT:
            self.found[kind].append(data)
        else:
            self.omitted += 1


@contextmanager
def watch():
    notes = Notes()
    token = active.set(notes)
    try:
        yield notes
    finally:
        active.reset(token)


def note(kind, **data):
    if notes := active.get():
        notes.add(kind, data)


def tests(passed, log, what):
    """Note a run of tests, with the count that the test program itself printed."""
    counts = re.findall(r"(?m)^(?:Ran|# pass) (\d{1,7})\b", log or "")
    note(
        "checks",
        what=what or "tests",
        passed=bool(passed),
        count=sum(map(int, counts)) or None,
    )
