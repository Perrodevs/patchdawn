"""How the files of a project were at each moment, from the journal of writes.

The journal already keeps every text before and after each write. This module reads
it as a line of moments. A saved point adds a name and the texts of files that
PatchDawn never wrote. Nothing here changes a project file or calls a model.
"""

import hashlib
import json
import time
import zlib
from dataclasses import dataclass, field

from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import (
    clean,
    has_secret,
    invert,
    read,
    redact,
    safe_name,
)

POINTS = 30
SPACE = 50_000_000  # bytes of saved points per project, once compressed
NAME = 40
WORDS = {
    "now",
    "exact",
    "parts",
    "previous",
    "save",
    "forget",
    "compare",
    "all",
    "start",
}
START = (0, 0)
KINDS = {
    "delete": "Deleted",
    "move": "Moved",
    "redo": "Brought back",
    "restore": "Restored",
    "workspace": "Combined change",
}


def ensure_tables(db):
    # Additive tables. Older versions ignore them and keep using the journal.
    db.execute("""CREATE TABLE IF NOT EXISTS rewind_log(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, watermark INTEGER NOT NULL,
        at REAL NOT NULL, back INTEGER NOT NULL, edits TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS points(
        project TEXT NOT NULL, name TEXT NOT NULL, lookup TEXT NOT NULL,
        at REAL NOT NULL, watermark INTEGER NOT NULL, rewinds INTEGER NOT NULL,
        files TEXT NOT NULL, PRIMARY KEY(project,lookup))""")
    db.execute("""CREATE TABLE IF NOT EXISTS point_texts(
        project TEXT NOT NULL, hash TEXT NOT NULL, data BLOB NOT NULL,
        PRIMARY KEY(project,hash))""")


def note_rewind(store, edits, *, back=False):
    """A rewind changes files without a journal row. Called in its transaction."""
    if edits:
        store.db.execute(
            """INSERT INTO rewind_log(project,watermark,at,back,edits) VALUES(?,
               (SELECT coalesce(max(id),0) FROM changes WHERE project=?),?,?,?)""",
            (
                store.key,
                store.key,
                time.time(),
                back,
                json.dumps([{k: e[k] for k in ("name", "old", "new")} for e in edits]),
            ),
        )


# Moments ----------------------------------------------------------------------


@dataclass
class Moment:
    number: int
    key: tuple  # Its last write. Later writes have a greater one.
    at: float | None
    title: str
    files: list = field(default_factory=list)
    ids: list = field(default_factory=list)


def _requests(store, chat, known):
    """The message that led to each write of a chat."""
    if chat not in known:
        row = store.db.execute(
            "SELECT history FROM chats WHERE project=? AND id=?", (store.key, chat)
        ).fetchone()
        found, message = {}, ""
        for entry in json.loads(row["history"]) if row else ():
            if (
                entry.get("role") == "user"
                and not entry.get("checkpoint")
                and entry.get("kind") in (None, "request", "goal_request")
            ):
                message = " ".join(redact(clean(entry["content"])).split())
            elif number := entry.get("change_id"):
                found[number] = message
        known[chat] = found
    return known[chat]


def moments(store):
    """Every operation that reached the disk, oldest first. Texts are not loaded."""
    rows = store.db.execute(
        """SELECT c.id,c.name,c.chat,c.target,b.batch,t.batch AS undone,o.at
           FROM changes c LEFT JOIN batches b ON b.change_id=c.id
           LEFT JOIN batches t ON t.change_id=c.target
           LEFT JOIN origins o ON o.change_id=c.id
           WHERE c.project=? AND c.state IN ('applied','undone','reverted')
           ORDER BY c.id""",
        (store.key,),
    ).fetchall()
    events = [((row["id"], 0), row) for row in rows]
    for row in store.db.execute(
        "SELECT id,watermark,at,back,edits FROM rewind_log WHERE project=?",
        (store.key,),
    ):
        events.append(((row["watermark"], row["id"]), row))
    events.sort(key=lambda event: event[0])
    result, group, chats, titles = [], None, {}, {}
    for key, row in events:
        if key[1]:
            title = (
                t("Returned from /rewind")
                if row["back"]
                else t("Went back with /rewind")
            )
            names = [edit["name"] for edit in json.loads(row["edits"])]
            result.append(Moment(len(result) + 1, key, row["at"], title, names))
            group = None
            continue
        same = row["target"] is not None, row["batch"] or row["undone"]
        if group == same and same[1]:
            moment = result[-1]
        else:
            moment = Moment(len(result) + 1, key, row["at"], "")
            result.append(moment)
        group = same
        moment.key = key
        moment.ids.append(row["id"])
        if row["name"] not in moment.files:
            moment.files.append(row["name"])
        if not moment.title:
            if row["target"] is not None:
                before = titles.get(row["target"], "")
                moment.title = t("Undid") + (f" · {before}" if before else "")
            else:
                kind = t(KINDS.get((row["batch"] or "").partition(":")[0], ""))
                asked = _requests(store, row["chat"], chats).get(row["id"], "")
                moment.title = kind or asked or t("A change without its message")
        titles[row["id"]] = moment.title
    return result


def writes(store, after=START, until=None, name=None):
    """Every write later than a moment, oldest first, as (key, name, old, new)."""
    found = [
        ((row["id"], 0), row["name"], row["old"], row["new"])
        for row in store.db.execute(
            """SELECT id,name,old,new FROM changes WHERE project=? AND id>? AND id<=?
               AND state IN ('applied','undone','reverted') AND (? IS NULL OR name=?)""",
            (store.key, after[0], until[0] if until else 2**62, name, name),
        )
    ]
    found += [
        write
        for write in _rewinds(store)
        if write[0] > after
        and (until is None or write[0] <= until)
        and name in (None, write[1])
    ]
    # Two files of one rewind share a key, and their order does not matter.
    return sorted(found, key=lambda write: write[0])


def _rewinds(store):
    return [
        ((row["watermark"], row["id"]), edit["name"], edit["old"], edit["new"])
        for row in store.db.execute(
            "SELECT id,watermark,edits FROM rewind_log WHERE project=? ORDER BY id",
            (store.key,),
        )
        for edit in json.loads(row["edits"])
    ]


def _newest(store, until):
    """The text that each file had at a moment, as far as the journal knows."""
    found = {
        row["name"]: ((row["id"], 0), row["new"])
        for row in store.db.execute(
            """SELECT id,name,new FROM changes WHERE id IN (
               SELECT max(id) FROM changes WHERE project=? AND id<=?
               AND state IN ('applied','undone','reverted') GROUP BY name)""",
            (store.key, until[0]),
        )
    }
    for key, name, _, new in _rewinds(store):
        if key <= until and key > found.get(name, (START,))[0]:
            found[name] = key, new
    return {name: text for name, (_, text) in found.items()}


def _next(store, after):
    """The text that each file had just before its first write after a moment."""
    found = {
        row["name"]: ((row["id"], 0), row["old"])
        for row in store.db.execute(
            """SELECT id,name,old FROM changes WHERE id IN (
               SELECT min(id) FROM changes WHERE project=? AND id>?
               AND state IN ('applied','undone','reverted') GROUP BY name)""",
            (store.key, after[0]),
        )
    }
    for key, name, old, _ in _rewinds(store):
        if key > after and (name not in found or key < found[name][0]):
            found[name] = key, old
    return {name: text for name, (_, text) in found.items()}


def now(store, name):
    """The text on disk. None means that there is no file."""
    try:
        return read(store.root, name)
    except FileNotFoundError:
        return None


# States -----------------------------------------------------------------------


@dataclass
class State:
    """Files at one moment. Only a saved point knows about the whole project."""

    key: tuple
    label: str
    files: dict
    point: bool = False


def at(store, moment):
    """The files that PatchDawn wrote, as they were right after a moment."""
    files = {**_next(store, moment.key), **_newest(store, moment.key)}
    return State(moment.key, _label(moment), files)


def _label(moment):
    if not moment.number:
        return t("before PatchDawn changed anything")
    return t(
        "right after {number} · {title}",
        number=moment.number,
        title=moment.title[:60],
    )


def start():
    return Moment(0, START, None, t("Before PatchDawn changed anything"))


def last(store):
    """What PatchDawn left in each file the last time it wrote it."""
    return _newest(store, (2**62, 2**62))


# Saved points -----------------------------------------------------------------


def _name(text):
    name = " ".join(text.split()).strip("\"'")
    if (
        not name
        or len(name) > NAME
        or not name.isprintable()
        or name.isdecimal()
        or name.casefold() in WORDS
        or safe_name(name)
        or has_secret(name)
    ):
        raise ValueError(
            t(
                "Choose another name, with letters and up to {name} characters. Try /timeline save before the redesign",
                name=NAME,
            )
        )
    return name


def paths(row):
    """The files of a point, without reading their texts."""
    return list(json.loads(row["files"]))


def points(store):
    """Saved points, newest first, without their texts."""
    return store.db.execute(
        """SELECT name,lookup,at,watermark,rewinds,files FROM points
           WHERE project=? ORDER BY at DESC""",
        (store.key,),
    ).fetchall()


def find(store, text):
    lookup = " ".join(text.split()).strip("\"'").casefold()
    return next((row for row in points(store) if row["lookup"] == lookup), None)


def used(store):
    return store.db.execute(
        "SELECT coalesce(sum(length(data)),0) FROM point_texts WHERE project=?",
        (store.key,),
    ).fetchone()[0]


def _clean_up(store):
    """Delete the texts that no point uses. Called in a transaction."""
    kept = set()
    for row in points(store):
        kept.update(json.loads(row["files"]).values())
    for (number,) in store.db.execute(
        "SELECT hash FROM point_texts WHERE project=?", (store.key,)
    ).fetchall():
        if number not in kept:
            store.db.execute(
                "DELETE FROM point_texts WHERE project=? AND hash=?",
                (store.key, number),
            )


def save(store, text, files):
    """Keep the texts that a scan just read, under a name."""
    name = _name(text or time.strftime("%Y-%m-%d %H.%M.%S"))
    with store.exclusive():
        # A write of another terminal may be halfway. Finish or undo it first.
        store.recover()
        for path, seen in files.items():
            if now(store, path) != seen:
                raise ValueError(
                    t("{path} changed meanwhile. Nothing was saved.", path=clean(path))
                )
        saved = points(store)
        if any(row["lookup"] == name.casefold() for row in saved):
            raise ValueError(t("There is already a point called {name}.", name=name))
        if len(saved) >= POINTS:
            raise ValueError(
                t(
                    "This project already has {points} points. Remove one with /timeline forget NAME.",
                    points=POINTS,
                )
            )
        listed = {}
        with store.db:
            for path, seen in files.items():
                data = seen.encode()
                listed[path] = number = hashlib.sha256(data).hexdigest()
                store.db.execute(
                    "INSERT OR IGNORE INTO point_texts VALUES(?,?,?)",
                    (store.key, number, zlib.compress(data)),
                )
            if used(store) > SPACE:
                raise ValueError(
                    t(
                        "The points of this project would use more than {value} MB. Remove one with /timeline forget NAME.",
                        value=SPACE // 1_000_000,
                    )
                )
            store.db.execute(
                """INSERT INTO points VALUES(?,?,?,?,
                   (SELECT coalesce(max(id),0) FROM changes WHERE project=?),
                   (SELECT coalesce(max(id),0) FROM rewind_log WHERE project=?),?)""",
                (
                    store.key,
                    name,
                    name.casefold(),
                    time.time(),
                    store.key,
                    store.key,
                    json.dumps(listed),
                ),
            )
    return name


def forget(store, row):
    with store.exclusive(), store.db:
        store.db.execute(
            "DELETE FROM points WHERE project=? AND lookup=?",
            (store.key, row["lookup"]),
        )
        _clean_up(store)


def _point_key(row):
    return row["watermark"], row["rewinds"]


def numbers(row):
    """The number that identifies the text of each file of a point."""
    return json.loads(row["files"])


def same_text(number, text):
    return text is not None and hashlib.sha256(text.encode()).hexdigest() == number


def opened(store, row):
    """Read a point back. A text that does not match its number is never used."""
    listed, files = json.loads(row["files"]), {}
    texts = dict(
        store.db.execute(
            "SELECT hash,data FROM point_texts WHERE project=?", (store.key,)
        ).fetchall()
    )
    for path, number in listed.items():
        # A text that is gone is not an empty file, also when the file was empty.
        try:
            data = zlib.decompress(texts[number])
            if hashlib.sha256(data).hexdigest() != number:
                raise ValueError(number)
            files[path] = data.decode()
        except (KeyError, TypeError, ValueError, zlib.error) as exc:
            raise ValueError(
                t(
                    "The point {name} is damaged in {path}. Nothing was changed.",
                    name=row["name"],
                    path=clean(path),
                )
            ) from exc
    key = _point_key(row)
    # These appeared later, by the hand of PatchDawn, so they were not there.
    for name, old in _next(store, key).items():
        if name not in files and old is None:
            files[name] = None
    return State(key, t("at the point {name}", name=row["name"]), files, True)


# Going back -------------------------------------------------------------------

SAME = "same"  # already like that
BACK = "back"  # only PatchDawn changed it since
KEPT = "kept"  # goes back and keeps lines that the person changed
YOURS = "yours"  # only the person changed it since
CLASH = "clash"  # both changed the same place
LOCKED = "locked"  # cannot be read as text


@dataclass(frozen=True)
class Step:
    name: str
    now: str | None
    then: str | None
    result: str | None
    kind: str


def steps(store, state, names=None, *, exact=False):
    """Work out each file before anything is written.

    Undo what PatchDawn wrote after the moment, newest first. What remains different
    from the text of that moment was changed by the person.
    """
    later, wrote = {}, last(store)
    for _, name, old, new in writes(store, state.key):
        later.setdefault(name, []).append((old, new))
    found = []
    for name in sorted(state.files if names is None else names):
        then = state.files[name]
        try:
            current = now(store, name)
        except (OSError, ValueError, RuntimeError):
            found.append(Step(name, None, then, None, LOCKED))
            continue
        if current == then:
            found.append(Step(name, current, then, then, SAME))
            continue
        # Nobody loses text when a missing file comes back. The person may have
        # removed it on purpose, so it still counts as their change.
        gone = current is None and wrote.get(name, then) is not None
        # A file that only the person made is never removed.
        theirs = then is None and name not in later
        if (exact and not theirs) or (gone and names is not None):
            found.append(Step(name, current, then, then, BACK))
            continue
        result, kind = current, YOURS
        if name in later and not gone:
            try:
                for old, new in reversed(later[name]):
                    result = invert(name, old, new, result)
                kind = BACK if result == then else KEPT
                if result == current:
                    kind = YOURS
            except ValueError:
                result, kind = current, CLASH
        found.append(Step(name, current, then, result, kind))
    return found


def went_back(store, name):
    """Tell whether the last write of a file already was a way back."""
    every = writes(store, name=name)
    if not every:
        return False
    (number, rewind), *_ = every[-1]
    if rewind:
        return True
    row = store.db.execute(
        """SELECT c.target,b.batch FROM changes c
           LEFT JOIN batches b ON b.change_id=c.id WHERE c.id=?""",
        (number,),
    ).fetchone()
    return row["target"] is not None or (row["batch"] or "").startswith("restore:")


def versions(store, name):
    """Other texts that a file had, newest first, as (where, label, text)."""
    found, seen = [], set()
    try:
        current = now(store, name)
    except (OSError, ValueError, RuntimeError):
        raise ValueError(
            t("{name} cannot be read as text now.", name=clean(name))
        ) from None
    listed = {moment.key: moment for moment in [start(), *moments(store)]}
    every = writes(store, name=name)
    states = []
    if every:
        states.append((START, None, every[0][2]))
        for key, _, _, new in every:
            moment = next(m for k, m in sorted(listed.items()) if k >= key)
            states.append((moment.key, None, new))
    for row in points(store):
        files = opened(store, row).files
        if name in files:
            states.append((_point_key(row), row, files[name]))
    states.sort(key=lambda state: (state[0], state[1] is not None))
    for key, row, text in reversed(states):
        if text == current or text in seen or text is None:
            continue
        seen.add(text)
        if row is None:
            moment = listed[key]
            found.append((str(moment.number), moment.at, moment.title, text))
        else:
            found.append((row["name"], row["at"], t("Point you saved"), text))
    return found
