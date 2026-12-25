"""Delete, move and rename the files a person names. The model has no part here.

Each step goes through the journal, so /undo brings the files back.
"""

import os
import re
import uuid
from pathlib import Path

from continuum_code.workspace.workspace import (
    PROTECTED,
    clean,
    has_secret,
    parent_fd,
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
        raise ValueError(f"{clean(name)} may hold a key. Do this one yourself.")
    if name in session.files:
        found = name
    else:
        same = [n for n in session.files if n.rpartition("/")[2] == name]
        if len(same) > 1:
            raise ValueError(
                "Several files have that name. Write one: " + clean(", ".join(same[:6]))
            )
        if not same:
            there = os.path.lexists(session.root / name)
            raise ValueError(
                f"{clean(name)} is not a text file PatchDawn can read and bring back."
                if there
                else f"There is no {clean(name)} in this project. See /files."
            )
        found = same[0]
    if PROTECTED.search(found):
        raise ValueError(
            f"{clean(found)} is a test or a rules file, so it is protected. "
            "Do this one yourself."
        )
    if has_secret(session.files[found]):
        raise ValueError(f"{clean(found)} may hold a key. Do this one yourself.")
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
        raise ValueError("The AI only reads now. Use /workspace first.")
    if session.pending():
        raise ValueError("Decide on the waiting changes first · /apply or /discard")
    session.reset()


def _record(session, text, number, batch):
    session.log("assistant", text, change_id=number, batch_id=batch)


def _done(session):
    session.reset()
    session.undo = list(session.store.active())
    session.save()


def delete(session, names, yes):
    if not names:
        raise ValueError("Which file? Try /delete notes.txt")
    _ready(session)
    chosen = list(dict.fromkeys(_find(session, name) for name in names))
    for name in chosen:
        lines = len(session.files[name].splitlines())
        print(f"  {clean(name)} · {lines} line{'' if lines == 1 else 's'}")
        if used := [n for n in mentions(session, name) if n not in chosen]:
            print("    Named in", clean(", ".join(used[:4])))
    count = f"{len(chosen)} files" if len(chosen) > 1 else clean(chosen[0])
    if not yes(f"Delete {count}? /undo can bring it back."):
        print("  Nothing was deleted.")
        return False
    store, batch, gone = session.store, f"delete:{uuid.uuid4().hex}", []
    store.batch, store.approval = batch, "You asked to delete it"
    try:
        for name in chosen:
            number = store.commit(name, session.files[name], None, remove=True)
            _record(session, "Deleted · " + name, number, batch)
            gone.append(name)
    finally:
        store.batch, store.approval = None, ""
        _done(session)
        left = [n for n in chosen if os.path.lexists(session.root / n)]
        if gone := [n for n in gone if n not in left]:
            print("  ✓ Deleted", clean(", ".join(gone)), "· /undo to bring it back")
        if left:
            print("  ▲ Still there ·", clean(", ".join(left)))
    return not left


def _target(session, old, new):
    new = new.removeprefix("./")
    folder = new.endswith("/") or (session.root / new).is_dir()
    if folder or not Path(new).suffix:
        new = f"{new.rstrip('/')}/{Path(old).name}"
    if not safe_name(new):
        raise ValueError(
            f"PatchDawn cannot write {clean(new)}. Use a text file inside this project."
        )
    if PROTECTED.search(new):
        raise ValueError(f"{clean(new)} is a protected name. Choose another.")
    if new == old:
        raise ValueError("It already has that name.")
    if os.path.lexists(session.root / new):
        same = (session.root / new).samefile(session.root / old)
        raise ValueError(
            "Only the capital letters change. Do this one yourself."
            if same
            else f"{clean(new)} already exists. Nothing was moved."
        )
    return new


def move(session, names, yes):
    if len(names) != 2:
        raise ValueError("Write the file and its new name. Try /move old.py new.py")
    _ready(session)
    old = _find(session, names[0])
    new = _target(session, old, names[1])
    text = session.files[old]
    used = mentions(session, old)
    print(f"  {clean(old)} → {clean(new)}")
    if used:
        print("  These files still use the old name ·", clean(", ".join(used[:6])))
    if not yes(f"Move {clean(old)} to {clean(new)}? /undo can move it back."):
        print("  Nothing was moved.")
        return False
    mode = os.stat(session.root / old, follow_symlinks=False).st_mode & 0o777
    store, batch = session.store, f"move:{uuid.uuid4().hex}"
    store.batch, store.approval = batch, "You asked to move it"
    try:
        number = store.commit(new, None, text)
        _record(session, "Created by a move · " + new, number, batch)
        with parent_fd(session.root, new, False) as folder:
            fd = os.open(Path(new).name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=folder)
            try:
                os.fchmod(fd, mode)
            finally:
                os.close(fd)
        number = store.commit(old, text, None, remove=True)
        _record(session, "Moved away · " + old, number, batch)
    finally:
        store.batch, store.approval = None, ""
        _done(session)
        here = (session.root / new).is_file()
        there = os.path.lexists(session.root / old)
        if here and not there:
            print("  ✓ Moved to", clean(new), "· /undo to move it back")
        elif here:
            print(
                f"  ▲ Copied, but {clean(old)} is still there · /undo removes the copy"
            )
    if used:
        print("  To update them, ask: change the imports after the move")
    return here and not there
