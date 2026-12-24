"""Give the next version its number from the changelog.

Write what changed under "## Unreleased · Title (local)" in CHANGELOG.md. Then:

    python3 -m tools.version            Show the next number and change nothing
    python3 -m tools.version --apply    Write it in the program and the documents
    python3 -m tools.version --as 12.0.0 --apply    Use a number Pollito chose

Only fixes, where every line starts with "Fix", raise the last number. Anything
new raises the middle one. A line that starts with "Breaking" stops here, because
a new series needs a person to decide. This never commits, tags or publishes.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGES = "CHANGELOG.md"
PROGRAM = "continuum_code/terminal/terminal_ui.py"
REFERENCE = "docs/reference.md"
HEADING = re.compile(r"^## (\d+\.\d+\.\d+|Unreleased) · (.+)$", re.MULTILINE)
NUMBER = re.compile(r'^VERSION = "(\d+\.\d+\.\d+)"$', re.MULTILINE)
# A single line of news is written on the same line as the name.
LETTER = re.compile(
    r"^HIGHLIGHTS = (?:\(\n.*?^\)|\(\"[^\n]*\",\))$", re.MULTILINE | re.DOTALL
)
# The welcome letter shows three lines and has to fit an 80-column window.
LINES, WIDTH = 3, 72


def current(program):
    found = NUMBER.findall(program)
    if len(found) != 1:
        raise ValueError(f"{PROGRAM} needs exactly one VERSION.")
    return found[0]


def section(changes):
    """Return the unreleased heading and its lines, or None."""
    headings = list(HEADING.finditer(changes))
    # Old sections further down kept that name. Only the top one is waiting.
    if not headings or headings[0][1] != "Unreleased":
        return None
    if len(headings) > 1 and headings[1][1] == "Unreleased":
        raise ValueError(f"Join the Unreleased sections at the top of {CHANGES}.")
    end = headings[1].start() if len(headings) > 1 else len(changes)
    items = re.findall(r"^- (.+)$", changes[headings[0].end() : end], re.MULTILINE)
    if not items:
        raise ValueError("The Unreleased section says nothing yet.")
    return headings[0], items


def following(version, items):
    if any(item.lower().startswith("breaking") for item in items):
        raise ValueError("A breaking change starts a new series. Ask Pollito first.")
    series, feature, fix = map(int, version.split("."))
    if all(re.match(r"fix(es|ed)?\b", item, re.IGNORECASE) for item in items):
        return f"{series}.{feature}.{fix + 1}"
    return f"{series}.{feature + 1}.0"


def highlights(items):
    """Take the first sentence of each line that fits the welcome letter."""
    found = []
    for item in items:
        text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", item).replace("`", "")
        sentence = re.match(r".+?[.!?](?=\s|$)", text)
        sentence = sentence[0] if sentence else text
        if len(sentence) <= WIDTH:
            found.append(sentence)
    if not found:
        raise ValueError(f"Start one line with a sentence of up to {WIDTH} letters.")
    return found[:LINES]


def chosen(version, number):
    """A number picked by a person still has to be new and higher."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", number):
        raise ValueError("Write the number like 12.0.0.")
    if tuple(map(int, number.split("."))) <= tuple(map(int, version.split("."))):
        raise ValueError(f"{number} is not higher than {version}.")
    return number


def plan(root, number=None):
    """Work out every new file before writing any. Return the number and the texts."""
    texts = {n: (root / n).read_text("utf-8") for n in (CHANGES, PROGRAM, REFERENCE)}
    old = current(texts[PROGRAM])
    pending = section(texts[CHANGES])
    if not pending:
        return old, None, {}
    heading, items = pending
    new = chosen(old, number) if number else following(old, items)
    if f"\n## {new} · " in texts[CHANGES]:
        raise ValueError(f"{new} is already in {CHANGES}.")
    start, end = heading.span(1)
    texts[CHANGES] = texts[CHANGES][:start] + new + texts[CHANGES][end:]
    quoted = "".join(
        '    "' + line.replace("\\", "\\\\").replace('"', '\\"') + '",\n'
        for line in highlights(items)
    )
    letter = f"HIGHLIGHTS = (\n{quoted})"
    program = NUMBER.sub(f'VERSION = "{new}"', texts[PROGRAM])
    program, letters = LETTER.subn(lambda _: letter, program)
    line = f"**{old} · "
    if letters != 1 or texts[REFERENCE].count(line) != 1:
        raise ValueError("The welcome letter or the reference changed shape.")
    texts[PROGRAM] = program
    texts[REFERENCE] = texts[REFERENCE].replace(line, f"**{new} · ")
    return old, new, texts


def main(args, root=ROOT):
    apply = args[-1:] == ["--apply"]
    rest = args[:-1] if apply else args
    if rest and (len(rest) != 2 or rest[0] != "--as"):
        raise SystemExit("Use python3 -m tools.version [--as NUMBER] [--apply]")
    try:
        old, new, texts = plan(root, rest[1] if rest else None)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    if not new:
        print(f"{old} · nothing new to number")
        return
    if apply:
        for name, text in texts.items():
            (root / name).write_text(text, "utf-8")
    print(f"{old} → {new}" + ("" if apply else " · add --apply to write it"))


if __name__ == "__main__":
    main(sys.argv[1:])
