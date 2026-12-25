"""Receipts: what a request really did, taken from the journal, the disk and the notes.

Nothing in a receipt comes from what a model says. A receipt holds names, sizes and
numbers that identify each text, never the text of a file. Each one carries the number
of the one before, so a later change to a receipt can be noticed.
"""

import difflib
import hashlib
import json
import platform
import re
import time
from contextlib import contextmanager
from pathlib import Path

from continuum_code.core import outcome, witness
from continuum_code.memory import timeline
from continuum_code.memory.session_schema import home
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import plain, said, saved, t
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import clean, has_secret, read, redact

FORMAT = 1
KEEP = 300  # receipts of one project
_FILES = 200
SOURCE = (
    "Every value comes from the program: its history, the disk and the checks it ran. "
    "None comes from what the AI said."
)
_COMPARE = 60_000  # characters. Counting the lines of a longer text is slow.
USAGE = "Use /proof, /proof list, /proof 12, /proof check 12, /proof export 12 or /proof forget 12."
# These repeat what the journal already knows, so the program can judge the result.
_EXACT = {
    "/undo": "The files are as they were before that change",
    "/redo": "The change is back exactly",
    "/restore": "The files are equal to the saved version",
    "/rewind": "The files are equal to the saved version",
    "/rollback": "The files are as they were before that task",
    "/batch": "The files are as they were before that change",
    "/delete": "The file is no longer in the project",
    "/move": "The file has its new name and the same text",
}


def ensure_tables(db):
    # Additive. Older versions ignore it. The numbers are never used twice.
    db.execute("""CREATE TABLE IF NOT EXISTS receipts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
        at REAL NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL)""")
    db.execute("""CREATE INDEX IF NOT EXISTS receipts_project
        ON receipts(project,id)""")


# Making one ---------------------------------------------------------------------


def _number(text):
    return None if text is None else hashlib.sha256(text.encode()).hexdigest()


def digest(body):
    """The number that identifies a receipt. Any change to it gives another one."""
    text = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def _plain(session, text, size=300):
    """Short text without keys and without the folders of this computer."""
    text = " ".join(redact(clean(text)).split())
    for folder, word in (
        (session.root, "PROJECT"),
        (home(), "PATCHDAWN"),
        (Path.home(), "~"),
    ):
        text = text.replace(str(folder), word)
    return text if len(text) <= size else text[: size - 1] + "…"


def _mark(store):
    rewinds = store.db.execute(
        "SELECT coalesce(max(id),0) FROM rewind_log WHERE project=?", (store.key,)
    ).fetchone()[0]
    return outcome.mark(store), rewinds


@contextmanager
def record(session, line):
    """Watch one command. Keep a receipt when it touched files or ran something."""
    if session.profile.chat:
        yield
        return
    store, started, clock = session.store, time.time(), time.perf_counter()
    session.outcome, session.last_task, session.answered_by = None, None, ""
    since = _mark(store)
    waiting = dict(session.pending())
    with witness.watch() as notes:
        try:
            yield
        except (KeyboardInterrupt, EOFError):
            notes.add("errors", {"text": "Stopped by the person"})
            raise
        except Exception as exc:
            notes.add("errors", {"text": str(exc) or type(exc).__name__})
            raise
        finally:
            # A receipt never decides whether the work is kept.
            try:
                if session.store is store:
                    _finish(session, line, since, waiting, notes, started, clock)
            except (OSError, ValueError, RuntimeError, store.db.Error) as exc:
                print(t("  Receipt not saved ·"), clean(said(exc))[:120])


def _finish(session, line, since, waiting, notes, started, clock):
    changed = timeline.writes(session.store, since)
    ran = notes.found["checks"] or notes.found["runs"]
    proposed = dict(session.pending())
    if not changed and not ran and (not proposed or proposed == waiting):
        return
    body = _body(session, line, since, changed, notes)
    body["started"] = round(started, 1)
    body["seconds"] = round(time.perf_counter() - clock, 1)
    number = save(session.store, body)
    session.receipt = number
    if changed:
        print(t("  Receipt {number} · /proof", number=number))


def _files(session, changed):
    first, last = {}, {}
    for _, name, old, new in changed:
        first.setdefault(name, old)
        last[name] = new
    found, gone = [], {}
    for name, new in last.items():
        old = first[name]
        try:
            now = read(session.root, name)
            state = "as written" if now == new else "different"
        except FileNotFoundError:
            state = "as written" if new is None else "missing"
        except (OSError, ValueError, RuntimeError):
            state = "not readable"
        row = {
            "name": name,
            "did": "deleted"
            if new is None
            else "created"
            if old is None
            else "unchanged"
            if old == new
            else "changed",
            "before": _number(old),
            "after": _number(new),
            "on_disk": state,
        }
        if len(old or "") + len(new or "") <= _COMPARE:
            rows = list(
                difflib.unified_diff(
                    (old or "").splitlines(), (new or "").splitlines(), n=0, lineterm=""
                )
            )[2:]
            row["added"] = sum(r.startswith("+") for r in rows)
            row["removed"] = sum(r.startswith("-") for r in rows)
        if new is not None and (problem := outcome.syntax(name, new)) is not None:
            row["syntax"] = problem or "fine"
        if new is None:
            gone[row["before"]] = name
        found.append(row)
    for row in found:
        if row["did"] == "created" and row["after"] in gone:
            row["moved_from"] = gone[row["after"]]
    return found


def _calls(notes):
    """One line for each model, with the counts that its server reported."""
    found = {}
    for call in notes.found["calls"]:
        row = found.setdefault(
            (call["provider"], call["model"]),
            {"provider": call["provider"], "model": call["model"], "calls": 0},
        )
        row["calls"] += 1
        for key in ("received", "generated"):
            if call[key] is not None:
                row[key] = row.get(key, 0) + call[key]
    return list(found.values())


def _request(session, line):
    """The words of the person, also when this command finishes an earlier request."""
    from continuum_code.core import tasks

    if not line.startswith("/"):
        return line, session.last_task
    number = tasks.proposal_id(session.history)
    if number and line.split()[0] in ("/apply", "/test", "/web", "/pick", "/continue"):
        return tasks.find(session.store, number)["prompt"], number
    return "", None


def _body(session, line, since, changed, notes):
    from continuum_code.core.app import COMMANDS
    from continuum_code.models import adaptive

    told, command = session.outcome, session.answered_by
    # Look again. More commands may have run after the request itself ended.
    result = outcome.settle(session, since[0], told.wanted if told else ())
    if told:
        result.wanted = told.wanted
        result.doubt(told.invented)
        result.deny(told.false)
    asked, task = _request(session, line)
    files = _files(session, changed)
    levels = {
        key: {"state": level.state, "why": level.why}
        for key, level in result.levels.items()
    }
    if not files:
        levels = {}  # Nothing was written, so there is nothing to prove about it.
    state = result.state
    exact = _EXACT.get(command)
    if exact and files:
        good = all(row["on_disk"] == "as written" for row in files)
        levels["files"] = {
            "state": outcome.GOOD if good else outcome.BAD,
            "why": "Written and read back"
            if good
            else "Not everything is as it should",
        }
        levels["meaning"] = {
            "state": outcome.GOOD if good else outcome.BAD,
            "why": exact if good else "The result is not the expected one",
        }
        state = outcome.VERIFIED if good else outcome.PARTIAL
    elif not files and not result.waiting:
        checks = [row["passed"] for row in notes.found["checks"] + notes.found["runs"]]
        state = "Checked" if all(checks) else outcome.FAILED
    pending = [
        text
        for key, text in (
            ("runs", "Run it, or its tests, before you trust it"),
            ("meaning", "Only you can tell if it is what you wanted"),
        )
        if files
        and levels.get(key, {}).get("state") not in (outcome.GOOD, None)
        and not (key == "runs" and (exact or "nothing to run" in levels[key]["why"]))
    ]
    return {
        "format": FORMAT,
        "patchdawn": VERSION,
        "python": platform.python_version(),
        "system": platform.system(),
        "command": command if command in COMMANDS else "message",
        "request": _plain(session, asked, 2000),
        "kind": adaptive.kind(asked) if asked else "",
        "task": task,
        "state": state,
        "levels": levels,
        "files": files[:_FILES],
        "files_omitted": max(0, len(files) - _FILES),
        "asked_for": list(result.wanted),
        "missing": list(result.missing),
        "waiting": list(result.waiting),
        "false_claims": [
            *result.false,
            *(
                f"The AI said it restored {clean(name)}. It wrote something new."
                for name in result.invented
            ),
        ],
        "checks": [_safe(session, row) for row in notes.found["checks"]],
        "runs": [_safe(session, row) for row in notes.found["runs"]],
        "answers": [
            {"question": _plain(session, row["question"]), "yes": row["yes"]}
            for row in notes.found["answers"]
        ],
        "writing": session.permission,
        "mode": session.mode,
        "models": [_safe(session, row) for row in _calls(notes)],
        "errors": [_plain(session, row["text"]) for row in notes.found["errors"]],
        "notes_omitted": notes.omitted,
        "to_check": pending,
        # The place in the history of the project just before this command.
        "checkpoint": list(since),
    }


def _safe(session, row):
    return {
        key: _plain(session, value) if isinstance(value, str) else value
        for key, value in row.items()
    }


def save(store, body):
    text = json.dumps(body, ensure_ascii=False)
    if has_secret(text):
        raise ValueError("it could contain a key.")
    with store.db:
        previous = store.db.execute(
            "SELECT digest FROM receipts WHERE project=? ORDER BY id DESC LIMIT 1",
            (store.key,),
        ).fetchone()
        body["previous"] = previous["digest"] if previous else None
        number = store.db.execute(
            "INSERT INTO receipts(project,at,digest,body) VALUES(?,?,?,?)",
            (
                store.key,
                time.time(),
                digest(body),
                json.dumps(body, ensure_ascii=False),
            ),
        ).lastrowid
        store.db.execute(
            """DELETE FROM receipts WHERE project=? AND id NOT IN (
               SELECT id FROM receipts WHERE project=? ORDER BY id DESC LIMIT ?)""",
            (store.key, store.key, KEEP),
        )
    return number


# Reading ------------------------------------------------------------------------


def find(store, number=None):
    row = store.db.execute(
        """SELECT * FROM receipts WHERE project=? AND (? IS NULL OR id=?)
           ORDER BY id DESC LIMIT 1""",
        (store.key, number, number),
    ).fetchone()
    if not row:
        raise ValueError(
            t("There is no receipt with that number here. See /proof list.")
            if number
            else t(
                "No receipts yet. PatchDawn makes one when it writes a file or runs "
                "something."
            )
        )
    return row


_MARKS = {outcome.GOOD: "✓", outcome.PARTLY: "●", outcome.BAD: "×", outcome.NONE: "·"}
_TITLES = {"files": "Files", "runs": "It runs", "meaning": "It is what you asked"}


def _when(body):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(body["started"]))


def _file(row, say):
    did = (
        say("moved from {name}", name=row["moved_from"])
        if row.get("moved_from")
        else say(row["did"])
    )
    parts = [row["name"], did]
    if "added" in row and row["did"] == "changed":
        parts.append(f"+{row['added']} −{row['removed']}")
    if row.get("syntax") not in (None, "fine"):
        parts.append(_saved(row["syntax"], say))
    parts.append(
        say(
            {"as written": "checked on disk"}.get(
                row["on_disk"], row["on_disk"] + " on disk"
            )
        )
    )
    return " · ".join(parts)


def _check(row, say):
    parts = [say(row["what"]), say("passed" if row["passed"] else "failed")]
    if row.get("count"):
        count = row["count"]
        parts.append(
            say("{count} test" if count == 1 else "{count} tests", count=count)
        )
    if row.get("detail"):
        parts.append(say(row["detail"]))
    return " · ".join(parts)


def _model(row, say):
    count = row["calls"]
    text = say("{count} answer" if count == 1 else "{count} answers", count=count)
    if "received" in row:
        text += say(
            " · {received} tokens in, {generated} out",
            received=row.get("received", 0),
            generated=row.get("generated", 0),
        )
    return f"{row['provider']} · {row['model']} · {text}"


def _saved(text, say):
    """A text of the program that the receipt keeps in English."""
    return saved(text, (*outcome.SAID, *outcome.WHY)) if say is t else text


def sections(body, levels=True, say=t):
    """The receipt as (title, lines). A saved copy stays in English."""
    yield (
        say("What you asked"),
        [body["request"] or say("The command {name}", name=body["command"])],
    )
    if levels:
        yield (
            say("What was proved"),
            [
                f"{_MARKS[level['state']]} {say(_TITLES[key])} · "
                f"{say(level['state'])} · {_saved(level['why'], say)}"
                for key, level in body["levels"].items()
            ],
        )
    yield say("Files"), [_file(row, say) for row in body["files"]]
    yield say("Not written yet"), body["waiting"]
    yield say("Asked for and missing"), body["missing"]
    yield (
        say("What the AI said and did not happen"),
        [_saved(text, say) for text in body["false_claims"]],
    )
    yield say("Checks"), [_check(row, say) for row in body["checks"] + body["runs"]]
    yield (
        say("Your answers"),
        [
            say("yes" if a["yes"] else "no") + " · " + a["question"]
            for a in body["answers"]
        ],
    )
    yield say("AI"), [_model(row, say) for row in body["models"]]
    yield say("Errors"), body["errors"]
    yield say("Still to check"), [say(text) for text in body["to_check"]]


def _back(store, body):
    """How to return to the moment before this receipt, if something was written."""
    if not body["files"]:
        return ""
    before = sum(
        moment.key <= tuple(body["checkpoint"]) for moment in timeline.moments(store)
    )
    return f"/restore {before}"


def show(session, row):
    body = json.loads(row["body"])
    print(
        t(
            "  Receipt {id} · pd-{code} · {when} · {seconds} s",
            id=row["id"],
            code=row["digest"][:6],
            when=_when(body),
            seconds=body["seconds"],
        )
    )
    print(t("  Result · {state}", state=t(body["state"])))
    for title, lines in sections(body):
        if lines:
            print("  " + title)
            for line in lines[:12]:
                print("    " + clean(line))
            if len(lines) > 12:
                print(t("    and {value} more", value=len(lines) - 12))
    if back := _back(session.store, body):
        print(t("  {back} returns your files to before this", back=back))
    if body["files"]:
        print(t("  /proof check {id} compares it with your files now", id=row["id"]))


def listing(session):
    rows = session.store.db.execute(
        "SELECT * FROM receipts WHERE project=? ORDER BY id DESC LIMIT 20",
        (session.store.key,),
    ).fetchall()
    if not rows:
        find(session.store)
    print(t("  Receipts of this project · the newest first"))
    for row in rows:
        body = json.loads(row["body"])
        names = [file["name"] for file in body["files"]] or body["waiting"]
        text = body["request"] or body["command"]
        print(
            clean(
                f"  {row['id']} · {_when(body)[5:]} · {t(body['state'])} · {text[:60]}"
                + (f" · {', '.join(names[:3])}" if names else "")
            )
        )
    print(t("  /proof {id} opens one", id=rows[0]["id"]))


def verify(session, number=None):
    """Compare a receipt with itself, with the one before and with the disk now."""
    store = session.store
    row = find(store, number)
    body = json.loads(row["body"])
    good = digest(body) == row["digest"]
    print(t("  Receipt {id} · pd-{code}", id=row["id"], code=row["digest"][:6]))
    print(
        t("  ✓ The receipt is as it was saved")
        if good
        else t("  × The receipt was changed after it was saved. Do not trust it.")
    )
    before = store.db.execute(
        "SELECT id,digest FROM receipts WHERE project=? AND id<? ORDER BY id DESC LIMIT 1",
        (store.key, row["id"]),
    ).fetchone()
    if before and before["digest"] == body["previous"]:
        print(t("  ✓ It follows receipt {id}", id=before["id"]))
    elif before or body["previous"]:
        print(
            t(
                "  · A receipt before this one is no longer here, so the order is not checked"
            )
        )
    later = {
        name: new
        for _, name, _, new in timeline.writes(store, tuple(body["checkpoint"]))
    }
    same = True
    for file in body["files"]:
        name = file["name"]
        try:
            now = _number(read(session.root, name))
        except FileNotFoundError:
            now = None
        except (OSError, ValueError, RuntimeError):
            now = "?"
        if now == file["after"]:
            print("  ✓", clean(name), t("· still the same"))
            continue
        same = False
        if now == "?":
            text = t("cannot be read now")
        elif name in later and _number(later[name]) == now:
            text = t("PatchDawn changed it later")
        else:
            text = t("changed outside PatchDawn since then")
        print("  ▲", clean(name), "·", text)
    if not good:
        return False
    if same and body["files"]:
        print(t("  Your files are exactly the ones in this receipt."))
    print(
        t(
            "  This finds changes made by mistake. Someone who can edit your data folder "
            "could also rewrite the receipt."
        )
    )
    return same


# Saving a copy and removing -------------------------------------------------------


def markdown(row):
    body = json.loads(row["body"])

    def quoted(text):
        # Untrusted text stays inside a code span, so it cannot add links or images.
        text = clean(str(text)).replace("`", "'").replace("\n", " ")
        return f"`{text}`"

    lines = [
        "# PatchDawn receipt",
        "",
        f"- Receipt: {row['id']} · pd-{row['digest'][:6]}",
        f"- Result: **{body['state']}**",
        f"- When: {_when(body)} · {body['seconds']} s",
        f"- PatchDawn {body['patchdawn']} · Python {body['python']} · {body['system']}",
        f"- Digest: {row['digest']}",
    ]
    for title, rows in sections(body, say=plain):
        if rows:
            lines += ["", f"## {title}", "", *(f"- {quoted(text)}" for text in rows)]
    lines += [
        "",
        SOURCE,
        "",
    ]
    return "\n".join(lines)


def export(session, words, yes):
    from continuum_code.workspace.review_export import _save

    kinds = [w.lower() for w in words if w.lower() in ("json", "md", "markdown")]
    numbers = [w for w in words if w.isascii() and w.isdigit() and len(w) < 18]
    if len(kinds) + len(numbers) != len(words) or len(numbers) > 1 or len(kinds) > 1:
        raise ValueError(t(USAGE))
    row = find(session.store, int(numbers[0]) if numbers else None)
    if kinds == ["json"]:
        text = (
            json.dumps(
                {
                    "receipt": row["id"],
                    "digest": row["digest"],
                    "body": json.loads(row["body"]),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
    else:
        text = markdown(row)
    if has_secret(text):
        raise ValueError(t("The receipt could contain a key. Nothing was saved."))
    view.details(text.splitlines())
    if not yes(t("Save this receipt in the PatchDawn data folder?")):
        print(t("  Nothing was saved."))
        return None
    name = _save(
        home(), f"receipt-{row['id']}", text, ".json" if kinds == ["json"] else ".md"
    )
    print(t("  ✓ Saved in the PatchDawn data folder · {name}", name=name))
    return name


def forget(session, word, yes):
    store = session.store
    if word == "all":
        count = store.db.execute(
            "SELECT count(*) FROM receipts WHERE project=?", (store.key,)
        ).fetchone()[0]
        if not count:
            find(store)
        question = t(
            "Delete the {count} receipts of this project? This cannot be undone.",
            count=count,
        )
        rows = None
    else:
        if not re.fullmatch(r"[1-9][0-9]{0,16}", word):
            raise ValueError(t(USAGE))
        rows = find(store, int(word))["id"]
        question = t("Delete receipt {rows}? This cannot be undone.", rows=rows)
    if not yes(question + t(" Your files and your history stay.")):
        print(t("  Nothing was deleted."))
        return
    with store.db:
        store.db.execute(
            "DELETE FROM receipts WHERE project=? AND (? IS NULL OR id=?)",
            (store.key, rows, rows),
        )
    print(t("  ✓ Deleted. Your files did not change."))


def command(session, arg, yes):
    words = arg.split()
    action = words[0].lower() if words else ""
    if not words:
        return show(session, find(session.store))
    if action == "list" and len(words) == 1:
        return listing(session)
    if action == "check" and len(words) <= 2:
        number = words[1] if len(words) == 2 else ""
        if number and not re.fullmatch(r"[1-9][0-9]{0,16}", number):
            raise ValueError(t(USAGE))
        return verify(session, int(number) if number else None)
    if action == "export":
        return export(session, words[1:], yes)
    if action == "forget" and len(words) == 2:
        return forget(session, words[1].lower(), yes)
    if len(words) == 1 and re.fullmatch(r"[1-9][0-9]{0,16}", action):
        return show(session, find(session.store, int(action)))
    raise ValueError(t(USAGE))
