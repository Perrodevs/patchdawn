"""Delete, move and rename the files a person names. The model has no part here.

Each step goes through the journal, so /undo brings the files back.
"""

import os
import re
import uuid
from pathlib import Path

from continuum_code.terminal.language import plural, t
from continuum_code.workspace.workspace import (
    PROTECTED,
    clean,
    has_secret,
    read,
    safe_name,
)


def words(text):
    """Split names. Quotes keep a name with spaces together."""
    return [
        quoted or plain
        for quoted, plain in re.findall(r'"([^"]+)"|([^\s"]+)', text.replace("'", '"'))
    ]


def _find(session, name):
    """The project file a person means by a name."""
    name = name.removeprefix("./")
    if name in session.masked_files:
        raise ValueError(
            t("{name} may hold a key. Do this one yourself.", name=clean(name))
        )
    if name in session.files:
        found = name
    else:
        same = [n for n in session.files if n.rpartition("/")[2] == name]
        if len(same) > 1:
            raise ValueError(
                t("Several files have that name. Write one: ")
                + clean(", ".join(same[:6]))
            )
        if not same:
            there = os.path.lexists(session.root / name)
            raise ValueError(
                t(
                    "{name} is not a text file PatchDawn can read and bring back.",
                    name=clean(name),
                )
                if there
                else t(
                    "There is no {name} in this project. See /files.", name=clean(name)
                )
            )
        found = same[0]
    if PROTECTED.search(found):
        raise ValueError(
            t(
                "{found} is a test or a rules file, so it is protected. Do this one yourself.",
                found=clean(found),
            )
        )
    if has_secret(session.files[found]):
        raise ValueError(
            t("{found} may hold a key. Do this one yourself.", found=clean(found))
        )
    return found


def mentions(session, name):
    """Other files that name this one, or import it."""
    stem = Path(name).stem
    words = [re.escape(Path(name).name)]
    if name.endswith(".py"):
        words.append(rf"(?:import|from)\s+(?:\w+\.)*{re.escape(stem)}\b")
    else:
        words.append(rf"[\"'][./\w-]*/{re.escape(stem)}[\"']")
    pattern = re.compile("|".join(words))
    return [
        n for n, text in session.files.items() if n != name and pattern.search(text)
    ]


def _ready(session):
    if session.mode == "plan":
        raise ValueError(t("The AI only reads now. Use /workspace first."))
    if session.pending():
        raise ValueError(t("Decide on the waiting changes first · /apply or /discard"))
    session.reset()


def _together(session, kind, approval, edits, gone):
    """Write every step or none, and record them as one operation."""
    store, batch = session.store, f"{kind}:{uuid.uuid4().hex}"
    store.approval = approval
    try:
        numbers = store.together(edits, lambda: store.record_group(edits, batch))
    except (OSError, ValueError):
        session.reset()
        raise
    finally:
        store.approval = ""
    for edit, number in zip(edits, numbers, strict=True):
        what = gone if edit["new"] is None else "Created by a move"
        session.log(
            "assistant", f"{what} · {edit['name']}", change_id=number, batch_id=batch
        )
    _done(session)


def _done(session):
    session.reset()
    session.undo = list(session.store.active())
    session.save()


def delete(session, names, yes):
    if not names:
        raise ValueError(t("Which file? Try /delete notes.txt"))
    _ready(session)
    chosen = list(dict.fromkeys(_find(session, name) for name in names))
    for name in chosen:
        lines = len(session.files[name].splitlines())
        print(
            plural(
                lines,
                "  {name} · {count} line",
                "  {name} · {count} lines",
                name=clean(name),
            )
        )
        if used := [n for n in mentions(session, name) if n not in chosen]:
            print(t("    Named in"), clean(", ".join(used[:4])))
    count = (
        t("{chosen} files", chosen=len(chosen)) if len(chosen) > 1 else clean(chosen[0])
    )
    if not yes(t("Delete {count}? /undo can bring it back.", count=count)):
        print(t("  Nothing was deleted."))
        return False
    edits = [{"name": n, "old": session.files[n], "new": None} for n in chosen]
    _together(session, "delete", "You asked to delete it", edits, "Deleted")
    left = [n for n in chosen if os.path.lexists(session.root / n)]
    if gone := [n for n in chosen if n not in left]:
        print(t("  ✓ Deleted"), clean(", ".join(gone)), t("· /undo to bring it back"))
    if left:
        print(t("  ▲ Still there ·"), clean(", ".join(left)))
    return not left


def _target(session, old, new):
    new = new.removeprefix("./")
    folder = new.endswith("/") or (session.root / new).is_dir()
    if folder or not Path(new).suffix:
        new = f"{new.rstrip('/')}/{Path(old).name}"
    if not safe_name(new):
        raise ValueError(
            t(
                "PatchDawn cannot write {new}. Use a text file inside this project.",
                new=clean(new),
            )
        )
    if PROTECTED.search(new):
        raise ValueError(
            t("{new} is a protected name. Choose another.", new=clean(new))
        )
    if new == old:
        raise ValueError(t("It already has that name."))
    if os.path.lexists(session.root / new):
        same = (session.root / new).samefile(session.root / old)
        raise ValueError(
            t("Only the capital letters change. Do this one yourself.")
            if same
            else t("{new} already exists. Nothing was moved.", new=clean(new))
        )
    return new


def move(session, names, yes):
    if len(names) != 2:
        raise ValueError(t("Write the file and its new name. Try /move old.py new.py"))
    _ready(session)
    old = _find(session, names[0])
    new = _target(session, old, names[1])
    text = session.files[old]
    used = mentions(session, old)
    print(f"  {clean(old)} → {clean(new)}")
    if used:
        print(t("  These files still use the old name ·"), clean(", ".join(used[:6])))
    if not yes(
        t(
            "Move {old} to {new}? /undo can move it back.",
            old=clean(old),
            new=clean(new),
        )
    ):
        print(t("  Nothing was moved."))
        return False
    edits = [
        {"name": new, "old": None, "new": text},
        {"name": old, "old": text, "new": None, "to": new},
    ]
    _together(session, "move", "You asked to move it", edits, "Moved away")
    try:
        same = read(session.root, new) == text
    except (OSError, ValueError, RuntimeError):
        same = False
    if not same or os.path.lexists(session.root / old):
        print(t("  ▲ It moved, and something changed it since · /timeline"))
        return False
    print(t("  ✓ Moved to"), clean(new), t("· /undo to move it back"))
    if used:
        print(t("  To update them, ask: change the imports after the move"))
    return True
