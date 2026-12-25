"""Rewind an approved set of changes, preserving the original chat and manual edits."""

import json
import os
import time
from datetime import datetime

from continuum_code.memory import timeline, traces
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import (
    clean,
    has_secret,
    invert,
    new_test,
    read,
    redact,
    reverse,
    validate,
    write,
)

USAGE = "/rewind [N chat|files|both] or /rewind undo"


def ensure_tables(db):
    # One recovery intent and one reversible operation per project. Both are
    # private, additive tables. Existing chats and change IDs stay in place.
    db.execute("""CREATE TABLE IF NOT EXISTS rewind_intents(
        project TEXT PRIMARY KEY, edits TEXT NOT NULL, started INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS rewind_last(
        project TEXT PRIMARY KEY, source INTEGER NOT NULL, result INTEGER NOT NULL,
        revision INTEGER NOT NULL, watermark INTEGER NOT NULL,
        edits TEXT NOT NULL, tasks TEXT NOT NULL)""")
    # The permissions of a file that PatchDawn took away, to bring it back the same.
    db.execute("""CREATE TABLE IF NOT EXISTS file_modes(
        project TEXT NOT NULL, name TEXT NOT NULL, mode INTEGER NOT NULL,
        PRIMARY KEY(project,name))""")


def _read(root, name):
    try:
        return read(root, name)
    except FileNotFoundError:
        validate(root, name, None, created=True)
        return None


def _made(edit):
    """The journal shows that this whole file came or went with PatchDawn."""
    whole = None in (edit["old"], edit["new"])
    return {"created": True} if whole and new_test(edit["name"]) else {}


def _permissions(store, name):
    row = store.db.execute(
        "SELECT mode FROM file_modes WHERE project=? AND name=?", (store.key, name)
    ).fetchone()
    return row[0] if row else None


def _how(store, edit, there):
    """What `write` has to know. A file that comes back has its permissions again."""
    mode = _permissions(store, edit["name"]) if there is None else None
    return _made(edit) | ({} if mode is None else {"mode": mode})


def _remember(store, edits):
    """Note the permissions of what goes away. A moved file takes them along."""
    for edit in edits:
        if edit["new"] is None and edit["old"] is not None:
            info = os.stat(store.root / edit["name"], follow_symlinks=False)
            for name in (edit["name"], edit.get("to")):
                if name:
                    store.db.execute(
                        "INSERT OR REPLACE INTO file_modes VALUES(?,?,?)",
                        (store.key, name, info.st_mode & 0o777),
                    )


def _put_back(store, edit):
    """Return one file to how it was. False when a newer text was kept instead."""
    name, old, new = edit["name"], edit["old"], edit["new"]
    traces.settle(store, traces.GROUP, name, old, new)
    if _now(store, name) == old:
        return True
    if _still_ours(store, edit):
        with store.db:
            trace = traces.Trace(store, traces.GROUP, name)
        try:
            write(store.root, name, new, old, **_how(store, edit, new), trace=trace)
            return True
        except (OSError, ValueError):
            if _now(store, name) == new:
                raise  # Nobody changed it, so it is a problem of the disk.
    print(t("  ▲ Stopped halfway · external change preserved ·"), clean(name))
    return False


def _now(store, name):
    try:
        return _read(store.root, name)
    except (OSError, ValueError, RuntimeError):
        return object()  # No longer a text file that PatchDawn may read.


def _still_ours(store, edit):
    """What is there has our text, and this group put it there."""
    name, old, new = edit["name"], edit["old"], edit["new"]
    if _now(store, name) != new:
        return False
    mine = traces.ours(store, traces.GROUP, name, new)
    # Version 12.4 left no trace. Nothing gets lost, except by deleting a file.
    return old is not None if mine is None else mine


def recover(store):
    """Roll back an interrupted group, including a crash during rollback.

    Must hold writes.lock. Never replay the rest of a partially executed plan.
    Only what this group put there goes away, never a file that just looks the same.
    """
    row = store.db.execute(
        "SELECT edits,started FROM rewind_intents WHERE project=?", (store.key,)
    ).fetchone()
    if not row:
        return False
    stuck, kept = [], []
    for edit in reversed(json.loads(row["edits"])[: row["started"]]):
        try:
            if not _put_back(store, edit):
                kept.append(edit["name"])
        except (OSError, ValueError, RuntimeError) as exc:
            stuck.append(edit["name"])
            print(t("  ▲ Not back yet ·"), clean(edit["name"]), "·", clean(said(exc)))
    if stuck:
        # Keep the plan. The next write or the next start tries again.
        print(t("  Fix the access to those files and open PatchDawn again."))
        return False
    with store.db:
        store.db.execute("DELETE FROM rewind_intents WHERE project=?", (store.key,))
        traces.forget(store, traces.GROUP)
    print(t("  The change stopped halfway and was cancelled. Check /backups."))
    print(
        t("  The other files are as they were before it · /timeline")
        if kept
        else t("  Your files are as they were before it · /timeline")
    )
    return True


def _chat(store, number):
    row = store.db.execute(
        "SELECT * FROM chats WHERE project=? AND id=?", (store.key, number)
    ).fetchone()
    if not row:
        raise ValueError(t("Open a saved chat with /resume first."))
    return row


def _watermark(store):
    return store.db.execute(
        "SELECT coalesce(max(id),0) FROM changes WHERE project=?", (store.key,)
    ).fetchone()[0]


def _points(history):
    # IDs are entry positions in the immutable prefix, never counts from a
    # moving list of active files. Old chats have no per-message timestamps.
    return [
        i
        for i, item in enumerate(history)
        if item.get("role") == "user"
        and item.get("kind") in (None, "request", "goal_request")
    ] or ([0] if history else [])


def _label(item):
    when = item.get("rewind_at")
    clock = (
        datetime.fromtimestamp(when).strftime("%Y-%m-%d %H:%M:%S")
        if when
        else t("time unavailable")
    )
    return f"{clock} · {' '.join(redact(clean(item['content'])).split())[:110]}"


def _change_ids(history):
    return {item["change_id"] for item in history if item.get("change_id")}


def _list(store, history, points):
    active = {r["id"]: r["name"] for r in store.active() if r["chat"] == store.id}
    yield t("  Restore to just before a request · active files per turn")
    for n, i in enumerate(points, 1):
        section = history[i : points[n] if n < len(points) else None]
        names = sorted({clean(active[k]) for k in _change_ids(section) if k in active})
        yield (
            f"  {n} · {_label(history[i])} · {', '.join(names) or t('no active writes')}"
        )
    yield "  " + said(USAGE)


def _safe(text):
    if text is not None and (has_secret(text) or len(text.encode()) > 100000):
        raise ValueError(t("Sensitive or oversized file. Review it manually."))
    return text


def _backwards(store, history):
    wanted = _change_ids(history)
    groups = {}
    newer = set()
    for row in store.active():
        name = row["name"]
        if row["id"] not in wanted or row["chat"] != store.id:
            newer.add(name)
            continue
        if name in newer:
            raise ValueError(t("A newer edit overlaps this rewind. Review /backups."))
        if name not in groups:
            current = _safe(_read(store.root, name))
            groups[name] = {"name": name, "old": current, "new": current, "ids": []}
        edit = groups[name]
        edit["new"] = _safe(invert(name, row["old"], row["new"], edit["new"]))
        edit["ids"].append(row["id"])
    return list(groups.values())


def _forwards(store, last):
    if _watermark(store) != last["watermark"]:
        raise ValueError(t("Project writes changed since rewind. Check /backups."))
    edits = []
    for edit in json.loads(last["edits"]):
        current = _safe(_read(store.root, edit["name"]))
        if current != edit["new"] and (current is None or edit["new"] is None):
            raise ValueError(
                t("A file was created or removed manually. Nothing overwritten.")
            )
        restored = _safe(reverse(edit["old"], edit["new"], current))
        edits.append(dict(edit, old=current, new=restored))
    return edits


def _fork(store, history):
    number = store.db.execute(
        "INSERT INTO chats(project,updated,history,pending) VALUES(?,?,?,'{}')",
        (store.key, time.time(), json.dumps(history, ensure_ascii=False)),
    ).lastrowid
    # Copied requests must not reintroduce forgotten or superseded decisions.
    store.db.execute(
        "INSERT INTO decision_scans(project,chat,revision,entries) VALUES(?,?,0,?)",
        (store.key, number, len(history)),
    )
    return number


def _finish(store, edits, prefix, last):
    db = store.db
    source = store.id
    if last:
        for edit in edits:
            for number in edit["ids"]:
                if not db.execute(
                    """UPDATE changes SET state='applied'
                    WHERE project=? AND id=? AND state='undone' AND chat=?""",
                    (store.key, number, last["source"]),
                ).rowcount:
                    raise ValueError(t("Backup changed. Reopen the chat."))
        for task in json.loads(last["tasks"]):
            db.execute(
                "UPDATE tasks SET state='completed' WHERE project=? AND id=? AND state='reverted'",
                (store.key, task),
            )
        db.execute("DELETE FROM rewind_last WHERE project=?", (store.key,))
        result = last["source"]
        timeline.note_rewind(store, edits, back=True)
    else:
        tasks = []
        for edit in edits:
            for number in edit["ids"]:
                task = store.mark_undone(number)
                if task is not None:
                    tasks.append(task)
        timeline.note_rewind(store, edits)
        result = _fork(store, prefix) if prefix is not None else source
        db.execute(
            "INSERT OR REPLACE INTO rewind_last VALUES(?,?,?,?,?,?,?)",
            (
                store.key,
                source,
                result,
                store.rev + 1,
                _watermark(store),
                json.dumps(edits),
                json.dumps(tasks),
            ),
        )
    # Invalidate other open copies without replacing any history.
    db.execute(
        "UPDATE chats SET revision=revision+1 WHERE project=? AND id=?",
        (store.key, source),
    )
    db.execute(
        "UPDATE chats SET updated=? WHERE project=? AND id=?",
        (time.time(), store.key, result),
    )
    return result


def _check(store, session, history):
    store.check_revision()
    row = _chat(store, store.id)
    if (
        session.pending()
        or json.loads(row["pending"])
        or json.loads(json.dumps(session.history)) != history
        or json.loads(row["history"]) != history
        or store.db.execute(
            """SELECT 1 FROM tasks WHERE project=? AND chat=? AND
               state IN ('running','paused','pending')""",
            (store.key, store.id),
        ).fetchone()
    ):
        raise ValueError(t("Finish or cancel pending work and save this chat first."))


def command(session, arg, confirm, show_diff, details):
    store = session.store
    if store.id is None:
        print(t("  No saved turns. Send a message or use /resume."))
        return
    store.check_revision()
    history = json.loads(_chat(store, store.id)["history"])
    points = _points(history)
    if arg in ("", "list"):
        details(_list(store, history, points))
        return
    _check(store, session, history)
    original = store.id, store.rev, store.key, session.mode
    prefix = None
    last = store.db.execute(
        "SELECT * FROM rewind_last WHERE project=?", (store.key,)
    ).fetchone()
    mode = None
    if arg == "undo":
        if not last or last["result"] != store.id:
            raise ValueError(t("No reversible rewind in this chat."))
        _check_last(store, last)
        edits = _forwards(store, last) if json.loads(last["edits"]) else []
        print(
            t(
                "  Return to original chat {source} · current chat kept.",
                source=last["source"],
            )
        )
    else:
        parts = arg.split()
        if (
            len(parts) not in (1, 2)
            or not parts[0].isdecimal()
            or not 1 <= int(parts[0]) <= len(points)
        ):
            raise ValueError(USAGE)
        mode = parts[1] if len(parts) == 2 else "both"
        if mode not in ("chat", "files", "both"):
            raise ValueError(USAGE)
        i = points[int(parts[0]) - 1]
        edits = _backwards(store, history[i:]) if mode != "chat" else []
        print(t("  Before ·"), _label(history[i]))
        if mode != "files":
            prefix = history[:i]
            print(
                t(
                    "  New chat · keep {i} of {history} entries. Original stays at /resume {id}.",
                    i=i,
                    history=len(history),
                    id=store.id,
                )
            )
        elif not edits:
            print(t("  No active writes to reverse."))
            return
        else:
            print(t("  Keep this chat unchanged."))
        if last:
            print(t("  Replaces the previous project rewind undo point."))
    for edit in edits:
        validate(store.root, edit["name"], edit["old"], **_made(edit))
        print(t("  File ·"), clean(edit["name"]))
        show_diff(edit["name"], edit["old"], edit["new"])
    if not edits:
        print(t("  No file changes."))
    if edits and session.mode == "plan":
        raise ValueError(t("Leave plan mode before changing files."))
    if not confirm(t("Undo this rewind?") if arg == "undo" else t("Rewind as shown?")):
        print(t("  Cancelled."))
        return
    with store.exclusive():
        store.recover()
        if (
            original != (store.id, store.rev, store.key, session.mode)
            or store is not session.store
        ):
            raise ValueError(t("Session changed during approval."))
        _check(store, session, history)
        current = store.db.execute(
            "SELECT * FROM rewind_last WHERE project=?", (store.key,)
        ).fetchone()
        if current != last:
            raise ValueError(t("Rewind changed during approval."))
        if arg == "undo":
            _check_last(store, last)
        elif mode != "chat" and edits != _backwards(store, history[i:]):
            raise ValueError(t("Files changed during approval."))
        for edit in edits:
            validate(store.root, edit["name"], edit["old"], **_made(edit))
        result = _apply(store, edits, prefix, last if arg == "undo" else None)
    session.resume(str(result))
    if original[3] == "plan":
        session.mode = "plan"
    print(
        t("  Restored · /resume {result}", result=result),
        "" if arg == "undo" else t("· /rewind undo"),
    )


def _check_last(store, last):
    if _chat(store, last["source"])["revision"] != last["revision"] or (
        last["source"] != store.id and store.rev != 0
    ):
        raise ValueError(t("Chat changed since rewind. Both chats were kept."))


def _apply(store, edits, prefix, last):
    def finish():
        if last:
            _check_last(store, last)
        return _finish(store, edits, prefix, last)

    return write_group(store, edits, finish)


def write_group(store, edits, finish):
    """Write several files as one step, or none of them. Must hold writes.lock.

    The plan is saved first, so a closed program leaves nothing halfway: the next
    start puts every file back. `finish` records the result in the same transaction
    that forgets the plan, and only after reading every file again.

    A file goes away only while everything written before it is still there.
    """
    db = store.db
    try:
        if edits:
            with db:
                if db.execute(
                    "SELECT 1 FROM rewind_intents WHERE project=?", (store.key,)
                ).fetchone():
                    raise ValueError(
                        t(
                            "An interrupted change still has files to put back. "
                            "Nothing was written."
                        )
                    )
                db.execute(
                    "INSERT INTO rewind_intents VALUES(?,?,0)",
                    (store.key, json.dumps(edits)),
                )
                _remember(store, edits)
            for pos, edit in enumerate(edits, 1):
                with db:
                    db.execute(
                        "UPDATE rewind_intents SET started=? WHERE project=?",
                        (pos, store.key),
                    )
                    trace = traces.Trace(store, traces.GROUP, edit["name"])
                if edit["old"] == edit["new"]:
                    continue  # Such as a file made and deleted in between.
                if edit["new"] is None:
                    for done in edits[: pos - 1]:
                        if done["new"] is not None:
                            validate(
                                store.root, done["name"], done["new"], **_made(done)
                            )
                write(
                    store.root,
                    edit["name"],
                    edit["old"],
                    edit["new"],
                    **_how(store, edit, edit["old"]),
                    trace=trace,
                )
        with db:
            db.execute("BEGIN IMMEDIATE")
            store.check_revision()
            for edit in edits:
                validate(store.root, edit["name"], edit["new"], **_made(edit))
            result = finish()
            db.execute("DELETE FROM rewind_intents WHERE project=?", (store.key,))
            traces.forget(store, traces.GROUP)
            return result
    except BaseException:
        recover(store)
        raise
