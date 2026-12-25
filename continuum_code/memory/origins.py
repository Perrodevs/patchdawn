"""Answer why a line is there, from what this computer already saved.

Every write goes through one journal. Each line of a file is matched with the
write that brought it, and each write with its message, decisions, tests and
approval. Nothing here calls a model, runs a command or changes a file.
"""

import difflib
import json
import re
import time

from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, read, redact

USAGE = "Use /why FILE, /why FILE:LINE or /replay [CHAT]."
BEFORE, OUTSIDE = None, 0
NAMES = {BEFORE: "already there", OUTSIDE: "written outside PatchDawn"}


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS origins(
        change_id INTEGER PRIMARY KEY, at REAL NOT NULL, approval TEXT NOT NULL)""")


def note(store, number, target):
    """Called inside the transaction that opens a write. Fixed words only."""
    if target is not None:
        approval = "You asked to undo"
    elif store.batch and store.batch.startswith("workspace:"):
        approval = "You approved the combined change of several projects"
    else:
        approval = store.approval or "Not recorded"
    store.db.execute(
        "INSERT INTO origins VALUES(?,?,?)", (number, time.time(), approval)
    )


def _text(value, limit=400):
    text = " ".join(redact(clean(str(value))).split())
    return text if len(text) <= limit else text[:limit] + "…"


# Lines ------------------------------------------------------------------------


def _carry(owners, old, new, owner):
    """Keep the owner of equal lines and give the rest to the new one."""
    a, b = old.splitlines(True), new.splitlines(True)
    found = []
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i, j, k, m in matcher.get_opcodes():
        found += owners[i:j] if tag == "equal" else [owner] * (m - k)
    return found


def _writes(store, name):
    return store.db.execute(
        """SELECT c.*,o.at,o.approval FROM changes c LEFT JOIN origins o
           ON o.change_id=c.id WHERE c.project=? AND c.name=?
           AND c.state IN ('applied','undone','reverted') ORDER BY c.id""",
        (store.key, name),
    ).fetchall()


def owners(rows, current):
    """Return one owner per line of the current text."""
    if not rows:
        return [BEFORE] * len(current.splitlines())
    text = rows[0]["old"] or ""
    lines = [BEFORE] * len(text.splitlines(True))
    known = {text: lines}

    def move(new, owner):
        # A text seen before gets its owners back, also after undo and /rewind.
        nonlocal text, lines
        if new not in known:
            known[new] = _carry(lines, text, new, owner)
        text, lines = new, known[new]

    for row in rows:
        move(row["old"] or "", OUTSIDE)
        move(row["new"] or "", row["id"])
    move(current, OUTSIDE)
    return lines


def _ranges(numbers):
    parts = []
    for n in sorted(numbers):
        if parts and parts[-1][1] == n - 1:
            parts[-1][1] = n
        else:
            parts.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in parts)


# Reasons ----------------------------------------------------------------------


def _history(store, chat):
    row = store.db.execute(
        "SELECT history FROM chats WHERE project=? AND id=?", (store.key, chat)
    ).fetchone()
    return json.loads(row["history"]) if row else []


def _request(entry):
    return (
        entry.get("role") == "user"
        and not entry.get("checkpoint")
        and entry.get("kind") in (None, "request", "goal_request")
        and entry["content"] not in ("Retry after failure", "Reintento tras fallo")
    )


def _plan(store, number):
    row = store.db.execute(
        """SELECT s.goal,s.position,s.text,c.decisions FROM batches b
           JOIN goal_steps s ON b.batch='task:'||s.task
           JOIN goals g ON g.id=s.goal AND g.project=?
           LEFT JOIN goal_context c ON c.goal=s.goal AND c.position=s.position
           WHERE b.change_id=?""",
        (store.key, number),
    ).fetchone()
    if not row:
        return []
    lines = [
        t(
            "Plan {goal}, step {position} · {text}",
            goal=row["goal"],
            position=row["position"],
            text=_text(row["text"]),
        )
    ]
    for item in json.loads(row["decisions"] or "[]"):
        found = store.db.execute(
            "SELECT name,choice FROM project_decisions WHERE project=? AND id=?",
            (store.key, item),
        ).fetchone()
        if found:
            lines.append(
                t(
                    "Decision · {name}: {choice}",
                    name=_text(found["name"]),
                    choice=_text(found["choice"]),
                )
            )
    return lines


def reasons(store, change):
    """Return the message, explanation, tests and approval of one write."""
    history = _history(store, change["chat"])
    end = next(
        (i for i, e in enumerate(history) if e.get("change_id") == change["id"]), None
    )
    message = reply = model = test = None
    if end is not None:
        for entry in reversed(history[:end]):
            if "implementation" in entry and model is None:
                model = entry["implementation"] or t("plugin or several models")
            elif "test_result" in entry and model is None and test is None:
                # A test before the last proposal did not see this change.
                test = entry
            elif entry.get("kind") == "reply" and reply is None:
                reply = entry["content"]
            if _request(entry):
                message = entry
                break
    lines = []
    if message:
        lines.append(t("You asked · {content}", content=_text(message["content"])))
    else:
        lines.append(t("You asked · no message saved for this change"))
    lines += _plan(store, change["id"])
    if model:
        author = " ".join(map(str, model)) if isinstance(model, list) else model
        lines.append(t("Written by · {author}", author=_text(author)))
    if reply:
        lines.append(t("It said · {reply}", reply=_text(reply)))
    if test:
        lines.append(t("Tests · {content}", content=_text(test["content"])))
        if missed := (test.get("uncovered") or {}).get(change["name"]):
            lines.append(t("No test ran new lines {missed}", missed=_ranges(missed)))
    else:
        lines.append(t("Tests · none ran on this change before it was applied"))
    lines.append(
        t(
            "Approval · {value}",
            value=said(change["approval"] or "not recorded before 9.3"),
        )
    )
    return lines


def _when(stamp):
    return (
        time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp)) if stamp else "earlier"
    )


def why(store, text):
    """Yield the origin of each part of a file."""
    match = re.fullmatch(r"(.+?):([1-9]\d{0,6})", text)
    name, line = (match[1], int(match[2])) if match else (text, None)
    if not name:
        raise ValueError(USAGE)
    rows = _writes(store, name)
    try:
        current = read(store.root, name)
    except FileNotFoundError:
        if not rows:
            raise ValueError("File not found.") from None
        current = ""
    found = {}
    for number, owner in enumerate(owners(rows, current), 1):
        found.setdefault(owner, []).append(number)
    if line:
        found = {o: [line] for o, numbers in found.items() if line in numbers}
        if not found:
            raise ValueError("That line does not exist.")
        yield f"{clean(name)}:{line} │ {_text(current.splitlines()[line - 1])}"
    else:
        yield t(
            "{name} · {count} lines", name=clean(name), count=len(current.splitlines())
        )
    for owner in (BEFORE, OUTSIDE):
        if owner in found:
            yield t(
                "  Lines {value} · {value2}",
                value=_ranges(found[owner]),
                value2=said(NAMES[owner]),
            )
    for row in reversed(rows):
        if row["id"] in found:
            yield ""
            yield (
                t(
                    "  Lines {value} · change {id} · {at} · chat {value2}",
                    value=_ranges(found[row["id"]]),
                    id=row["id"],
                    at=_when(row["at"]),
                    value2=row["chat"] or "-",
                )
            )
            for item in reasons(store, row):
                yield "    " + item
    gone = [row for row in rows if row["id"] not in found and row["target"] is None]
    if gone and not line:
        yield ""
        yield t("  Earlier changes with no line left · ") + ", ".join(
            f"{row['id']}{' undone' if row['state'] == 'undone' else ''}"
            for row in gone
        )


# Replay -----------------------------------------------------------------------


def _step(store, entry, diff):
    text = redact(clean(entry["content"])).strip()
    if number := entry.get("change_id"):
        change = store.db.execute(
            """SELECT c.*,o.at,o.approval FROM changes c LEFT JOIN origins o
               ON o.change_id=c.id WHERE c.project=? AND c.id=?""",
            (store.key, number),
        ).fetchone()
        if change:
            title = t(
                "Applied · {name} · {at}",
                name=clean(change["name"]),
                at=_when(change["at"]),
            )
            lines = [
                redact(x) for x in diff(change["name"], change["old"], change["new"])
            ]
            return title, [
                *lines,
                t(
                    "Approval · {value}",
                    value=said(change["approval"] or "not recorded before 9.3"),
                ),
            ]
    if "test_result" in entry:
        return "Tests", [text]
    if entry.get("role") == "user":
        return (t("You") if _request(entry) else t("Context sent to the model")), [text]
    if entry.get("kind") == "proposal" or "implementation" in entry:
        model = entry.get("implementation")
        who = " · " + _text(" ".join(map(str, model))) if model else ""
        return "Proposal" + who, [text]
    return t("Answer") if entry.get("kind") == "reply" else t("Event"), [text]


def replay(session, value, diff):
    """Show a saved chat one step at a time. It only reads."""
    from continuum_code.terminal import console_view as view

    store = session.store
    if value and not value.isdecimal():
        raise ValueError(USAGE)
    number = store.resolve_chat(value) if value else store.id or store.latest_id()
    history = _history(store, number)
    if not history:
        raise ValueError("No saved chat to replay. Choose one with /chats.")
    print(
        t(
            "  Replay of chat {number} · {history} steps · nothing runs again",
            number=number,
            history=len(history),
        )
    )
    for i, entry in enumerate(history, 1):
        title, lines = _step(store, entry, diff)
        print(f"\n  {i}/{len(history)} · {title}")
        view.details([f"  {line}" for part in lines for line in part.splitlines()])
        if session.interactive and i < len(history):
            reply = view.ask(t("  Enter for the next step · q to stop › "))
            if reply.strip().lower() in ("q", "quit"):
                return
    print(t("\n  End of the replay"))
