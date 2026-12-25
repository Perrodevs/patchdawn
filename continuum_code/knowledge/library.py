"""Documents you added, searched on this computer and quoted with their place.

Only files you choose are read. Their text and a word index are kept in the
local database of the profile that added them. The original is never changed.
"""

import hashlib
import math
import os
import re
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from continuum_code.core import desktop
from continuum_code.knowledge import documents
from continuum_code.terminal import console_view as view
from continuum_code.terminal import picker
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact

USAGE = (
    "Use /library, /library add [FILE], /library ask QUESTION, /library search WORDS, "
    "/library use N N or all, /library open N [PLACE], /library cite [N], "
    "/library refresh N or /library remove N."
)
PASSAGE, MAX_DOCUMENTS = 900, 200
PICK = """
activate
try
    set chosenFile to choose file with prompt "PatchDawn — Choose a document to read"
    return POSIX path of chosenFile
on error number -128
    return ""
end try
"""
# Words that appear everywhere say nothing about a passage.
_COMMON = """a al algo ante como con cual cuales cuando de del desde donde el ella ellos en
    entre era es esa ese eso esta este esto fue ha han hay la las le les lo los mas me
    mi muy no nos o para pero por porque que quien se ser si sin sobre son su sus
    tambien te tiene un una uno unos y ya yo about an and are as at be been but by can
    did do does for from had has have he her his how i if in into is it its more not of
    on or our she so some than that the their them then there these they this to was we
    were what when where which who why will with would you your dice segun explica
    dime cuentame tell explain"""
COMMON = frozenset(_COMMON.split())


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS library(
        id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL,
        title TEXT NOT NULL, kind TEXT NOT NULL, path TEXT NOT NULL,
        digest TEXT NOT NULL, modified REAL NOT NULL, added REAL NOT NULL,
        note TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 1,
        UNIQUE(scope,path))""")
    db.execute("""CREATE TABLE IF NOT EXISTS library_passages(
        id INTEGER PRIMARY KEY, document INTEGER NOT NULL, position INTEGER NOT NULL,
        place TEXT NOT NULL, text TEXT NOT NULL, words INTEGER NOT NULL)""")
    db.execute("""CREATE INDEX IF NOT EXISTS library_order
        ON library_passages(document,position)""")
    db.execute("""CREATE TABLE IF NOT EXISTS library_words(
        word TEXT NOT NULL, passage INTEGER NOT NULL, count INTEGER NOT NULL,
        PRIMARY KEY(word,passage)) WITHOUT ROWID""")


# Text -------------------------------------------------------------------------


def plain(text):
    """Lower case, no accents and no punctuation, to compare words and quotes."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    # A word cut by a line break in a PDF is still one word.
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)
    return " ".join(re.findall(r"\w+", text.replace("_", " ")))


def _stem(word):
    """Join plain singulars and plurals in Spanish and English."""
    if len(word) > 5 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        word = word[:-1]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def words(text):
    return [_stem(w) for w in plain(text).split() if len(w) > 1 and w not in COMMON]


def pieces(text):
    """Split a section into passages that end at a paragraph or a sentence."""
    current = ""
    for part in re.split(r"(\n\s*\n)", text):
        for bit in (
            [part] if len(part) <= PASSAGE else re.split(r"(?<=[.!?…])\s+", part)
        ):
            while len(bit) > PASSAGE * 2:
                cut = bit.rfind(" ", PASSAGE // 2, PASSAGE)
                cut = cut if cut > 0 else PASSAGE
                bit, rest = bit[:cut], bit[cut:]
                if current.strip():
                    yield current.strip()
                    current = ""
                yield bit.strip()
                bit = rest
            if current.strip() and len(current) + len(bit) > PASSAGE:
                yield current.strip()
                current = ""
            current += bit if not current or part is bit else " " + bit
    if current.strip():
        yield current.strip()


# Store ------------------------------------------------------------------------


def shelf(store):
    return store.db.execute(
        """SELECT l.*,(SELECT count(*) FROM library_passages p WHERE p.document=l.id)
           AS passages FROM library l WHERE scope=? ORDER BY id""",
        (store.profile,),
    ).fetchall()


def _erase_text(db, number):
    db.execute(
        "DELETE FROM library_words WHERE passage IN"
        "(SELECT id FROM library_passages WHERE document=?)",
        (number,),
    )
    db.execute("DELETE FROM library_passages WHERE document=?", (number,))


def _write(db, number, sections):
    position = 0
    for place, text in sections:
        for piece in pieces(text):
            position += 1
            found = Counter(words(piece))
            passage = db.execute(
                "INSERT INTO library_passages(document,position,place,text,words)"
                " VALUES(?,?,?,?,?)",
                (number, position, place, piece, sum(found.values())),
            ).lastrowid
            db.executemany(
                "INSERT INTO library_words VALUES(?,?,?)",
                [(word[:60], passage, n) for word, n in _short(found).items()],
            )
    return position


def _short(found):
    """Very long words are cut, so two of them can become the same one."""
    result = Counter()
    for word, count in found.items():
        result[word[:60]] += count
    return result


def add(store, value, *, replace=None):
    """Read one file and index it. The same file is never added twice."""
    path = Path(os.path.expanduser(value))
    kind, title, sections, note = documents.load(path)
    path = path.resolve()
    if path.stat().st_size == 0:
        raise ValueError(t("This file is empty."))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with store.exclusive(), store.db as db:
        row = db.execute(
            "SELECT * FROM library WHERE scope=? AND path=?",
            (store.profile, str(path)),
        ).fetchone()
        if row and replace is None and row["digest"] == digest:
            raise ValueError(
                t(
                    "{title} is already here as number {number}.",
                    title=clean(title),
                    number=row["id"],
                )
            )
        if not row and len(shelf(store)) >= MAX_DOCUMENTS:
            raise ValueError(
                t(
                    "The library holds {limit} documents. Remove one.",
                    limit=MAX_DOCUMENTS,
                )
            )
        values = (title, kind, digest, path.stat().st_mtime, time.time(), note)
        if row:
            number = row["id"]
            _erase_text(db, number)
            db.execute(
                "UPDATE library SET title=?,kind=?,digest=?,modified=?,added=?,note=?"
                " WHERE id=?",
                (*values, number),
            )
        else:
            number = db.execute(
                "INSERT INTO library(title,kind,digest,modified,added,note,scope,path)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (*values, store.profile, str(path)),
            ).lastrowid
        count = _write(db, number, sections)
    return number, title, count, note


def remove(store, number):
    with store.exclusive(), store.db as db:
        _erase_text(db, number)
        db.execute("DELETE FROM library WHERE id=?", (number,))


def find(store, value):
    number = value.removeprefix("#")
    if number.isascii() and number.isdigit() and len(number) < 10:
        for row in shelf(store):
            if row["id"] == int(number):
                return row
    raise ValueError(t("Choose a number from /library."))


def search(store, terms, *, limit=12, chosen=None):
    """Rank passages of the documents in use by how well they match the words."""
    db = store.db
    numbers = [r["id"] for r in shelf(store) if r["used"]] if chosen is None else chosen
    wanted = list(dict.fromkeys(words(terms)))[:40]
    if not numbers or not wanted:
        return []
    marks = ",".join("?" * len(numbers))
    total, average = db.execute(
        f"SELECT count(*),avg(words) FROM library_passages WHERE document IN ({marks})",
        numbers,
    ).fetchone()
    scores = defaultdict(float)
    for word in wanted:
        rows = db.execute(
            "SELECT p.id,w.count,p.words FROM library_words w JOIN library_passages p"
            f" ON p.id=w.passage WHERE w.word=? AND p.document IN ({marks})",
            (word, *numbers),
        ).fetchall()
        rarity = math.log(1 + (total - len(rows) + 0.5) / (len(rows) + 0.5))
        for number, count, size in rows:
            length = 0.25 + 0.75 * size / (average or 1)
            scores[number] += rarity * count * 2.2 / (count + 1.2 * length)
    best = sorted(scores, key=lambda p: (-scores[p], p))[:limit]
    return [passage(store, number) for number in best]


def neighbours(store, rows, limit):
    """Fill the free room with the text beside the best passages."""
    found = {r["id"]: r for r in rows}
    for row in rows:
        for near in (row["position"] - 1, row["position"] + 1):
            if len(found) >= limit:
                break
            beside = store.db.execute(
                "SELECT id FROM library_passages WHERE document=? AND position=?",
                (row["document"], near),
            ).fetchone()
            if beside:
                found.setdefault(beside[0], passage(store, beside[0]))
    return list(found.values())


def spread(store, rows, limit, chosen=None):
    """Passages from start to end of the documents a summary is about."""
    used = [r["id"] for r in shelf(store) if r["used"]] if chosen is None else chosen
    # With a match, summarize that document. Without one, all of them.
    about = [rows[0]["document"]] if rows else used
    found = []
    for number in about:
        every = [
            r[0]
            for r in store.db.execute(
                "SELECT id FROM library_passages WHERE document=? ORDER BY position",
                (number,),
            )
        ]
        room = max(1, limit // len(about))
        step = max(1, len(every) / room)
        found += [every[int(i * step)] for i in range(min(room, len(every)))]
    return [passage(store, number) for number in found[:limit]]


def passage(store, number):
    return store.db.execute(
        """SELECT p.*,l.title,l.kind FROM library_passages p
           JOIN library l ON l.id=p.document WHERE p.id=? AND l.scope=?""",
        (number, store.profile),
    ).fetchone()


def label(row):
    return f"{clean(row['title'])} · {clean(row['place'])}"


def changed(row):
    """Whether the original is newer than the copy, without opening it."""
    try:
        return os.stat(row["path"]).st_mtime != row["modified"]
    except OSError:
        return None


# Screen -----------------------------------------------------------------------


def _line(row):
    state = changed(row)
    parts = [
        clean(redact(row["title"])),
        row["kind"],
        f"{row['passages']} passage{'s' * (row['passages'] != 1)}",
    ]
    if not row["used"]:
        parts.append(t("not in use"))
    if state:
        parts.append(t("the original changed, /library refresh ") + str(row["id"]))
    elif state is None:
        parts.append(t("original moved or deleted"))
    return " · ".join(parts)


def text_lines(store, row, mark=None):
    """The document as it was read, with its places and one marked passage."""
    yield f"  {clean(redact(row['title']))} · {row['kind']}"
    if row["note"]:
        yield "  " + row["note"]
    place = None
    for item in store.db.execute(
        "SELECT * FROM library_passages WHERE document=? ORDER BY position",
        (row["id"],),
    ):
        if item["place"] != place:
            place = item["place"]
            yield f"\n  [{clean(place)}]"
        text = redact(clean(item["text"]))
        yield ("  › " if item["id"] == mark else "  ") + text.replace("\n", "\n  ")


def around(store, number):
    """One cited passage between its neighbours."""
    found = passage(store, number)
    if found is None:
        raise ValueError(t("That document was removed. Ask again."))
    yield f"  {label(found)}"
    for item in store.db.execute(
        "SELECT * FROM library_passages WHERE document=? AND position BETWEEN ? AND ?"
        " ORDER BY position",
        (found["document"], found["position"] - 1, found["position"] + 1),
    ):
        here = item["id"] == number
        yield f"\n  [{clean(item['place'])}]" + (t(" · cited here") if here else "")
        text = redact(clean(item["text"])).replace("\n", "\n  ")
        yield ("  › " if here else "  ") + text


def pause(lines):
    """Show a page over the list and wait before going back to it."""
    view.details(list(lines))
    if view.current_composer():
        try:
            view.ask(t("  Enter to go back › "), pager=True)
        except KeyboardInterrupt:
            return


def use(store, value):
    rows = shelf(store)
    if value == "all":
        numbers = {row["id"] for row in rows}
    else:
        numbers = {find(store, part)["id"] for part in value.replace(",", " ").split()}
    if not numbers:
        raise ValueError(t(USAGE))
    with store.db as db:
        db.executemany(
            "UPDATE library SET used=? WHERE id=?",
            [(row["id"] in numbers, row["id"]) for row in rows],
        )
    print(
        t(
            "  Answers use {chosen} of {total} documents",
            chosen=len(numbers),
            total=len(rows),
        )
    )


def panel(session, yes):
    store, start = session.store, 0
    while rows := shelf(store):
        found = picker.choose(
            t("Library"),
            [(r["id"], ("✓ " if r["used"] else "  ") + _line(r)) for r in rows],
            actions={"u": "use", "a": "add", "x": "remove"},
            hint=t("Enter read · u use or not · a add · x remove · Esc close")
            if view.current_composer().width >= 64
            else t("Esc close · Enter read · u · a · x"),
            start=start,
        )
        if found is None:
            return
        action, number = found
        start = next((i for i, r in enumerate(rows) if r["id"] == number), 0)
        if action == "add":
            _add(session, "", yes)
        elif action == "remove":
            _remove(store, rows[start], yes)
        elif action == "use":
            with store.db as db:
                db.execute("UPDATE library SET used=1-used WHERE id=?", (number,))
        else:
            pause(text_lines(store, rows[start]))


def _remove(store, row, yes):
    if yes(
        t(
            "Erase {title} and its index? The file stays.",
            title=clean(redact(row["title"])),
        )
    ):
        remove(store, row["id"])
        cards = store.db.execute(
            "SELECT count(*) FROM study_cards WHERE document=?", (row["id"],)
        ).fetchone()[0]
        if cards:
            print(
                t(
                    "  {cards} study cards still quote it. /study remove N erases a set.",
                    cards=cards,
                )
            )
        print(t("  ✓ Erased from the library. Your original file was not touched."))


def _add(session, value, yes):
    if not value:
        value = desktop.pick(
            t("Document"), PICK, t("Could not open the macOS file picker.")
        )
        if not value:
            return
    value = value.strip().strip("'\"")
    if desktop.MAC:
        # Terminal writes a backslash before spaces when a file is dropped on it.
        value = re.sub(r"\\(.)", r"\1", value)
    with view.working(t("Reading document")):
        number, title, count, note = add(session.store, value)
    print(
        t(
            "  ✓ {number} · {title} · {count} passages · only in this profile",
            number=number,
            title=clean(redact(title)),
            count=count,
        )
    )
    if note:
        print("  " + note)
    print(t("  /library ask QUESTION to get an answer with quotes"))


def command(session, arg, yes):
    from continuum_code.knowledge import answers

    store = session.store
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not action:
        rows = shelf(store)
        if not rows:
            interactive = getattr(session, "interactive", False)
            print(
                t("  Your library is empty.")
                + ("" if interactive else t(" /library add to choose a document."))
            )
            print(t("  It reads {supported}.", supported=t(documents.SUPPORTED)))
            if interactive and yes(t("Choose a document now?")):
                _add(session, "", yes)
        elif view.current_composer():
            panel(session, yes)
        else:
            for row in rows:
                print(f"  {row['id']} · {_line(row)}")
            print(t("  /library ask QUESTION · /library open N · /library use N N"))
    elif action == "add":
        _add(session, value, yes)
    elif action == "ask" and value:
        answers.ask_library(session, value)
    elif action == "cite" and (not value or value.isascii() and value.isdigit()):
        answers.cite(session, value)
    elif action == "search" and value:
        rows = search(store, value)
        if not rows:
            print(t("  No passage has those words in the documents in use."))
            return
        lines = []
        for row in rows:
            text = " ".join(redact(clean(row["text"])).split())
            lines += [f"  {row['document']} · {label(row)}", "    " + text[:300], ""]
        view.details(lines)
    elif action == "use" and value:
        use(store, value)
    elif action == "open" and value:
        number, _, place = value.partition(" ")
        row = find(store, number)
        lines = list(text_lines(store, row))
        if place:
            wanted = f"[{plain(place)}"
            at = next(
                (
                    i
                    for i, line in enumerate(lines)
                    if line.startswith("\n  [")
                    and ("[" + plain(line) + " ").startswith(wanted + " ")
                ),
                None,
            )
            if at is None:
                raise ValueError(t("That place is not in the document. Try page 2."))
            lines = [lines[0], *lines[at:]]
        view.details(lines)
    elif action == "refresh" and value:
        row = find(store, value)
        if not os.path.exists(row["path"]):
            raise ValueError(
                t("The original is no longer there. The saved copy stays.")
            )
        with view.working(t("Reading document")):
            number, title, count, _ = add(store, row["path"], replace=row["id"])
        print(
            t(
                "  ✓ {number} · {title} · {count} passages read again",
                number=number,
                title=clean(redact(title)),
                count=count,
            )
        )
    elif action == "remove" and value:
        _remove(store, find(store, value), yes)
    else:
        raise ValueError(t(USAGE))
