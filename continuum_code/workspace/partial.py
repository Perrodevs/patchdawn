"""Keep or reject parts of a proposal. Nothing here writes to the project."""

import difflib
from dataclasses import dataclass

from continuum_code.agents.team import CHECK_VERSION, fingerprint, latest_check
from continuum_code.terminal import console_view
from continuum_code.terminal.language import plural, t
from continuum_code.workspace.workspace import clean, has_secret, redact

KEYS = "[y] keep  [n] reject  [c] comment  [b] back  [a] keep rest  [d] reject rest"
BACK_KEYS = "[y] restore  [n] leave  [b] back  [a] restore rest  [d] leave rest"
MAX_COMMENT = 500


@dataclass(frozen=True)
class Part:
    """One change. The ranges are line slices of the old and the new text."""

    path: str
    old: tuple
    new: tuple


def parts(path, before, after):
    """Changes separated by one or two equal lines stay together."""
    if before is None:
        return [Part(path, (0, 0), (0, len(after.splitlines(True))))]
    old, new = before.splitlines(True), after.splitlines(True)
    matcher = difflib.SequenceMatcher(None, old, new)
    return [
        Part(path, (group[0][1], group[-1][2]), (group[0][3], group[-1][4]))
        for group in matcher.get_grouped_opcodes(1)
        for group in [[op for op in group if op[0] != "equal"]]
        if group
    ]


def select(before, after, changes, kept):
    """Rebuild the text with only the kept parts. Return None for no file."""
    if before is None:
        return after if all(part in kept for part in changes) else None
    old, new = before.splitlines(True), after.splitlines(True)
    text, position = [], 0
    for part in changes:
        text += old[position : part.old[0]]
        text += new[slice(*part.new)] if part in kept else old[slice(*part.old)]
        position = part.old[1]
    return "".join(text + old[position:])


def show(part, before, after, context=3):
    """The part as a unified diff, numbered like /diff for the whole file."""
    old, new = (before or "").splitlines(True), after.splitlines(True)
    first, last = part.old
    start, end = max(0, first - context), min(len(old), last + context)
    offset = part.new[0] - first

    def place(line, count):
        return f"{line + bool(count)},{count}"

    count = end - start + (part.new[1] - part.new[0]) - (last - first)
    yield f"@@ -{place(start, end - start)} +{place(start + offset, count)} @@"
    for sign, lines in (
        (" ", old[start:first]),
        ("-", old[first:last]),
        ("+", new[slice(*part.new)]),
        (" ", old[last:end]),
    ):
        for line in lines:
            yield clean(sign + line.rstrip("\r\n"))
            if not line.endswith(("\n", "\r")):
                yield t("  ↳ no final newline")


def added(before, after):
    """Numbers of the lines that the new text adds or changes."""
    return sorted(
        {
            number
            for part in parts("", before, after)
            for number in range(part.new[0] + 1, part.new[1] + 1)
        }
    )


def size(old, new):
    """Say how big a change is, such as 1 line changed."""
    if old is None:
        count = len(new.splitlines())
        return plural(count, "{count} line", "{count} lines")
    else:
        a, b = old.splitlines(), new.splitlines()
        matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
        count = sum(
            max(i2 - i1, j2 - j1)
            for tag, i1, i2, j1, j2 in matcher.get_opcodes()
            if tag != "equal"
        )
    return plural(count, "{count} line changed", "{count} lines changed")


def ranges(numbers):
    """Turn 3, 4, 5, 9 into (3, 5), (9, 9)."""
    found = []
    for number in sorted(numbers):
        if found and number == found[-1][1] + 1:
            found[-1][1] = number
        else:
            found.append([number, number])
    return [tuple(pair) for pair in found]


def places(numbers):
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges(numbers))


def status(session):
    """Say what the tests proved about exactly this proposal, and nothing else."""
    check = latest_check(session.history)
    tested = check and check[1]
    if not tested or tested != fingerprint(session.files):
        return t("Not tested yet · /test runs this exact proposal")
    if check[0] is not True or not tested.startswith(CHECK_VERSION):
        return t("Tests failed or incomplete for this proposal")
    entry = _entry(session)
    names = entry.get("content", "").rpartition(" · ")[2]
    note = t("Passed for this exact proposal · {names}", names=clean(names))
    missed = uncovered(session)
    if missed is None:
        return note + t(" · line use not measured")
    if not missed:
        return note + t(" · every new Python line ran")
    count = sum(map(len, missed.values()))
    return note + plural(
        count, " · {count} new line never ran", " · {count} new lines never ran"
    )


def _entry(session):
    tested = fingerprint(session.files)
    return next(
        (e for e in reversed(session.history) if e.get("tested_snapshot") == tested), {}
    )


def uncovered(session):
    """New lines that no test ran, or None when nothing was measured."""
    found = _entry(session).get("uncovered")
    if not isinstance(found, dict):
        return None
    pending = session.pending()
    return {
        path: [n for n in numbers if type(n) is int]
        for path, numbers in found.items()
        if path in pending and isinstance(numbers, list)
    }


def _comment():
    while True:
        text = console_view.ask(t("  What should change? [Enter to cancel] › ")).strip()
        if len(text) <= MAX_COMMENT and not has_secret(text):
            return text
        print(
            t(
                "  Use up to {max_comment} characters without secrets.",
                max_comment=MAX_COMMENT,
            )
        )


def choose(items, *, restoring=False):
    """Ask about each part. Nothing changes until every part has an answer."""
    queue = [
        part for path, (old, new) in items.items() for part in parts(path, old, new)
    ]
    answers = {}
    position = 0
    while position < len(queue):
        part = queue[position]
        before, after = items[part.path]
        print(
            t(
                "  Part {value} of {queue} · {path}",
                value=position + 1,
                queue=len(queue),
                path=clean(part.path),
            )
        )
        console_view.details(show(part, before, after))
        if part in answers:
            print(t("  Your answer ·"), answers[part] or "comment")
        choice = (
            console_view.ask(f"  {t(BACK_KEYS if restoring else KEYS)} › ")
            .strip()
            .lower()
        )
        if choice in ("y", "yes", "s", "si", "sí", "n", "no"):
            answers[part] = ("reject" if choice[0] == "n" else "keep", "")
        elif choice == "c" and not restoring:
            text = _comment()
            if not text:
                continue
            answers[part] = ("comment", text)
        elif choice == "b":
            position = max(0, position - 1)
            continue
        elif choice in ("a", "d"):
            for rest in queue[position:]:
                answers[rest] = ("keep" if choice == "a" else "reject", "")
            break
        else:
            letters = "y, n, b, a or d" if restoring else "y, n, c, b, a or d"
            kept = t("changes nothing") if restoring else t("keeps the proposal")
            print(
                t(
                    "  Type {letters}. Esc cancels and {kept}.",
                    letters=letters,
                    kept=kept,
                )
            )
            continue
        position += 1
    return queue, answers


def request(items, comments, result):
    """Describe the commented parts using their position in the revised files."""
    text = (
        "Revise the pending changes. The files already contain them. "
        "Change only what these review comments ask for and keep everything else."
    )
    for part, comment in comments:
        lines = items[part.path][1].splitlines(True)[slice(*part.new)]
        snippet = "".join(lines)[:800]
        where = result[part.path].find(snippet) if snippet else -1
        line = result[part.path].count("\n", 0, where) + 1 if where >= 0 else None
        text += f"\n\nFile {part.path}" + (f", near line {line}" if line else "")
        if snippet:
            text += "\nCurrent text (data):\n" + snippet
        else:
            text += "\nThis part removes lines."
        text += "\nComment: " + comment
    return text


def command(session, name, yes):
    items = session.review(name)
    if not items:
        print(t("  No pending proposals."))
        return
    before = fingerprint(session.files)
    print("  " + status(session))
    queue, answers = choose(items)
    kept = {part for part in queue if answers[part][0] != "reject"}
    comments = [(p, answers[p][1]) for p in queue if answers[p][0] == "comment"]
    rejected = len(queue) - len(kept)
    if not rejected and not comments:
        print(t("  Every part kept. Proposal unchanged · /test or /apply"))
        return
    print(
        t(
            "  Keep {value} · reject {rejected} · comment {comments}",
            value=len(kept) - len(comments),
            rejected=rejected,
            comments=len(comments),
        )
    )
    result = {
        path: select(old, new, [p for p in queue if p.path == path], kept)
        for path, (old, new) in items.items()
    }
    if rejected and not yes(t("Drop the rejected parts from this proposal?")):
        print(t("  Proposal unchanged."))
        return
    if fingerprint(session.files) != before:
        raise ValueError("Proposal changed during review. Start /pick again.")
    if rejected:
        session.reshape(result, f"Kept {len(kept)} of {len(queue)} parts")
    if not session.pending():
        return
    if comments and yes(
        t("Ask ") + redact(clean(session.model)) + t(" to revise the commented parts?")
    ):
        return session.run(request(items, comments, result), revise=True)
    if comments:
        print(t("  Commented parts are still in the proposal."))
    if rejected and session.mode != "plan":
        # A selection is a new proposal. Earlier results never carry over.
        session.resume_proposal()
