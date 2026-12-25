"""Undo and redo the last operation from the journal, never with a model.

An operation is everything written together, such as three new files. Text that
changed since is merged when it does not overlap. Otherwise nothing is written.
"""

import uuid

from continuum_code.memory.rewind import _read
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, has_secret, invert

REDO = "redo:"


def _batch(store, number):
    row = store.db.execute(
        "SELECT batch FROM batches WHERE change_id=?", (number,)
    ).fetchone()
    return row[0] if row else None


def batch(store, names):
    """The operation that last wrote one of these files."""
    row = next((row for row in store.active() if row["name"] in names), None)
    return row and _batch(store, row["id"])


def last(store, name=""):
    """The writes to undo, newest first. With a name, only its last write."""
    rows = store.active()
    if name:
        return next(([row] for row in rows if row["name"] == name), [])
    if not rows or not (group_id := _batch(store, rows[0]["id"])):
        return rows[:1]
    group = [row for row in rows if _batch(store, row["id"]) == group_id]
    oldest = {}
    for row in group:
        oldest[row["name"]] = row["id"]
    ids = {row["id"] for row in group}
    for row in rows:
        if row["id"] not in ids and row["id"] > oldest.get(row["name"], row["id"]):
            raise ValueError(
                t(
                    "{name} was changed by another request in between. Undo one file with /undo FILE.",
                    name=clean(row["name"]),
                )
            )
    return group


def undone(store):
    """The last undone operation that nothing newer replaced, or an empty list."""
    db = store.db
    used = set()
    for (name,) in db.execute(
        """SELECT DISTINCT b.batch FROM batches b JOIN changes c ON c.id=b.change_id
           WHERE c.project=? AND b.batch LIKE 'redo:%'""",
        (store.key,),
    ):
        used.update(int(n) for n in name.split(":")[1].split(",") if n.isdigit())
    rows = db.execute(
        """SELECT r.*,b.batch FROM changes r LEFT JOIN batches b ON b.change_id=r.target
           WHERE r.project=? AND r.state='reverted' ORDER BY r.id DESC""",
        (store.key,),
    ).fetchall()
    first = next((row for row in rows if row["id"] not in used), None)
    if first is None:
        return []
    newer = db.execute(
        """SELECT 1 FROM changes c LEFT JOIN batches b ON b.change_id=c.id
           WHERE c.project=? AND c.id>? AND c.target IS NULL
           AND c.state IN ('applied','undone')
           AND (b.batch IS NULL OR b.batch NOT LIKE 'redo:%') LIMIT 1""",
        (store.key, first["id"]),
    ).fetchone()
    if newer:
        return []
    if not first["batch"]:
        return [first]
    return [r for r in rows if r["batch"] == first["batch"] and r["id"] not in used]


def _plan(session, rows):
    """Compute every text before asking, so a conflict stops the whole operation."""
    now, steps = {}, []
    for row in rows:
        name = row["name"]
        if name not in now:
            now[name] = _read(session.root, name)
        current = now[name]
        restored = invert(name, row["old"], row["new"], current)
        if any(text and has_secret(text) for text in (current, restored)):
            raise ValueError(
                t("{name} may hold a key. Review it yourself.", name=clean(name))
            )
        steps.append((row, current, restored))
        now[name] = restored
    return steps


def _ready(session, action):
    if session.mode == "plan":
        raise ValueError(
            t("The AI only reads now. Use /workspace before /{action}.", action=action)
        )
    if session.pending():
        raise ValueError(t("Decide on the waiting changes first · /apply or /discard"))


def _moved(before, after):
    """The two names when an operation only gives a file another name."""
    gone = [name for name in before if after[name] is None]
    back = [name for name in before if before[name] is None]
    if len(before) == 2 and gone and back and before[gone[0]] == after[back[0]]:
        return gone[0], back[0]
    return None


def _show(session, steps):
    from continuum_code.core.app import show_diff

    before, after = {}, {}
    for row, current, restored in steps:
        before.setdefault(row["name"], current)
        after[row["name"]] = restored
    if names := _moved(before, after):
        print("  " + clean(" → ".join(names)))
        return before, after
    for name, text in before.items():
        show_diff(name, text, after[name])
    return before, after


def _describe(before, after):
    if names := _moved(before, after):
        return t("move {old} to {new}", old=clean(names[0]), new=clean(names[1]))
    parts = []
    for name, text in before.items():
        verb = (
            "delete"
            if after[name] is None
            else "bring back"
            if text is None
            else "restore"
        )
        parts.append(f"{t(verb)} {clean(name)}")
    return ", ".join(parts)


def _write(session, rows, find, before, after, finish):
    """Write every file or none. The operation must still be the approved one."""
    ids = [row["id"] for row in rows]

    def check():
        if [row["id"] for row in find()] != ids:
            raise ValueError(
                t("Another change arrived meanwhile. Nothing was written.")
            )

    edits = [{"name": n, "old": before[n], "new": after[n]} for n in before]
    if names := _moved(before, after):
        # The new place first. The old one goes only when that text is on disk.
        edits.sort(key=lambda edit: edit["name"] == names[0])
        edits[-1]["to"] = names[1]
    try:
        session.store.together(edits, finish, check)
    except (OSError, ValueError):
        session.reset()
        raise


def _finish(session, done, after, word):
    """Check the disk and say what was restored and what was not."""
    session.reset()
    session.undo = list(session.store.active())
    names = list(dict.fromkeys(done))
    if names:
        session.log("assistant", f"{word} · " + ", ".join(names))
        session.save()
    wrong = [name for name in names if _read(session.root, name) != after[name]]
    good = [name for name in names if name not in wrong]
    if good:
        print("  ✓", t(word), clean(", ".join(good)))
    if wrong:
        print(t("  ▲ The disk does not match after it ·"), clean(", ".join(wrong)))
    return good


def reject(session, yes):
    """Undo said while a proposal waits means the proposal, which is not on disk."""
    names = clean(", ".join(session.pending()))
    print(t("  Nothing was written yet, so there is nothing to undo on disk."))
    if yes(t("Reject the proposed changes to {names}?", names=names)):
        session.drop(session.pending())
        print(t("  ✓ Rejected. Your files are as they were."))
    else:
        print(t("  Kept · /diff to see them, /apply or /discard"))


def undo(session, name, yes):
    _ready(session, "undo")
    rows = last(session.store, name)
    if not rows:
        print(
            t("  Nothing to undo.")
            if not name
            else t("  PatchDawn has no change of {name} to undo.", name=clean(name))
        )
        return False
    steps = _plan(session, rows)
    before, after = _show(session, steps)
    only = clean(rows[0]["name"])
    question = (
        t("Undo the last change? It will {what}.", what=_describe(before, after))
        if len(before) > 1
        else t("Remove the newly created file {name}?", name=only)
        if after[rows[0]["name"]] is None
        else t("Undo the last change to {name}?", name=only)
    )
    if not yes(question):
        print(t("  Nothing was undone."))
        return False
    store = session.store
    records = [(row["id"], row["name"], now, back) for row, now, back in steps]
    _write(
        session,
        rows,
        lambda: last(store, name),
        before,
        after,
        lambda: store.record_undo(records),
    )
    good = _finish(session, before, after, "Undone")
    print(t("  /redo brings it back"))
    return len(good) == len(before)


def redo(session, yes):
    _ready(session, "redo")
    store = session.store
    rows = undone(store)
    if not rows:
        print(t("  Nothing to redo."))
        return False
    steps = _plan(session, rows)
    before, after = _show(session, steps)
    if not yes(
        t("Redo what you undid? It will {before}.", before=_describe(before, after))
    ):
        print(t("  Nothing was redone."))
        return False
    batch = f"{REDO}{','.join(str(r['id']) for r in rows)}:{uuid.uuid4().hex}"
    records = [{"name": r["name"], "old": now, "new": back} for r, now, back in steps]
    store.approval = "You asked to redo it"
    try:
        _write(
            session,
            rows,
            lambda: undone(store),
            before,
            after,
            lambda: store.record_group(records, batch),
        )
    finally:
        store.approval = ""
    return len(_finish(session, before, after, "Redone")) == len(before)
