"""See how the files were at any moment and return to it, never with a model.

Everything comes from the journal of writes and the points a person saves. Going back
is one more write in that journal, so /undo reverses it. It counts as done only after
reading every file again and finding the expected text.
"""

import time
import uuid

from continuum_code.memory import timeline
from continuum_code.memory.rewind import _made
from continuum_code.memory.timeline import BACK, CLASH, KEPT, LOCKED, SAME, YOURS
from continuum_code.terminal import console_view as view
from continuum_code.workspace import file_ops, partial
from continuum_code.workspace.workspace import clean, has_secret, validate

USAGE = (
    "Use /timeline, /timeline 3, /timeline save NAME, /timeline forget NAME or "
    "/timeline compare 3 [now] [FILE]."
)
RESTORE = (
    "Try /restore 3, /restore 3 index.html or /restore index.html. "
    "See the numbers with /timeline."
)


def _when(stamp):
    if not stamp:
        return "earlier"
    today = time.strftime("%Y-%m-%d") == time.strftime(
        "%Y-%m-%d", time.localtime(stamp)
    )
    return time.strftime("%H:%M" if today else "%Y-%m-%d %H:%M", time.localtime(stamp))


def _names(names, limit=3):
    names = list(names)
    more = len(names) - limit
    return clean(", ".join(names[:limit])) + (f" and {more} more" if more > 0 else "")


def _files(count):
    return f"{count} file{'' if count == 1 else 's'}"


# Look -------------------------------------------------------------------------


def _list(store, found):
    points = timeline.points(store)
    yield "  Your files over time · the newest first"
    rows = [((*m.key, 0), m) for m in found]
    rows += [((p["watermark"], p["rewinds"], 1), p) for p in points]
    for _, item in sorted(rows, key=lambda row: row[0], reverse=True):
        if isinstance(item, timeline.Moment):
            title = item.title if len(item.title) <= 70 else item.title[:69] + "…"
            yield (
                f"  {item.number} · {_when(item.at)} · {title} · {_names(item.files)}"
            )
        else:
            count = _files(len(timeline.paths(item)))
            yield f"  ★ {clean(item['name'])} · {_when(item['at'])} · point with {count}"
    if found:
        yield "  0 · Before PatchDawn changed anything"
    if changed := _by_hand(store):
        yield f"  Since then you changed {_names(changed)} yourself."


def _by_hand(store):
    """Files that are not as PatchDawn left them the last time."""
    found = []
    for name, text in timeline.last(store).items():
        try:
            same = timeline.now(store, name) == text
        except (OSError, ValueError, RuntimeError):
            same = False
        if not same:
            found.append(name)
    return found


def _state(store, words):
    """Read a moment from the first words. Return it with the words that are left."""
    if words and (words[0].isdecimal() or words[0].casefold() == "start"):
        number = 0 if words[0].casefold() == "start" else int(words[0][:9])
        found = [timeline.start(), *timeline.moments(store)]
        if number >= len(found):
            raise ValueError(f"There is no moment {number}. See /timeline.")
        return timeline.at(store, found[number]), words[1:]
    for size in range(len(words), 0, -1):
        if row := timeline.find(store, " ".join(words[:size])):
            return timeline.opened(store, row), words[size:]
    return None, words


def _pick(names, word):
    """The recorded file that a person means."""
    word = word.removeprefix("./")
    if word in names:
        return word
    same = [name for name in names if name.rpartition("/")[2] == word] or [
        name
        for name in names
        if word.casefold() in (name.casefold(), name.rpartition("/")[2].casefold())
    ]
    if len(same) > 1:
        raise ValueError(
            "Several files have that name. Write one: " + clean(", ".join(same[:6]))
        )
    if not same:
        raise ValueError(
            f"PatchDawn has no saved version of {clean(word)}. It keeps the files it "
            "wrote and the points you save with /timeline save."
        )
    return same[0]


def command(session, arg, yes):
    store = session.store
    words = file_ops.words(arg)
    action = words[0].casefold() if words else ""
    if action == "save":
        return _save(session, " ".join(words[1:]))
    if action == "forget":
        return _forget(store, " ".join(words[1:]), yes)
    if action == "compare":
        return _compare(session, words[1:])
    if words:
        return _show(session, words)
    found = timeline.moments(store)
    if not found and not timeline.points(store):
        print("  No history yet. It starts with the first file PatchDawn writes.")
        print("  /timeline save NAME keeps your files as they are now.")
        return None
    view.details(_list(store, found))
    print("  /timeline 1 shows what changed · /restore 1 returns to right after it")
    return None


def _show(session, words):
    from continuum_code.core.app import show_diff

    store = session.store
    if row := timeline.find(store, " ".join(words)):
        state = timeline.opened(store, row)
        there = [name for name, text in state.files.items() if text is not None]
        print(f"  ★ {clean(row['name'])} · {_when(row['at'])} · {_files(len(there))}")
        print("  " + _names(there, 12))
        print(f"  /restore {clean(row['name'])} · /timeline compare {row['name']}")
        return
    if len(words) != 1 or not words[0].isdecimal():
        raise ValueError(USAGE)
    found, number = timeline.moments(store), int(words[0][:9])
    if not 1 <= number <= len(found):
        raise ValueError(f"There is no moment {number}. See /timeline.")
    moment = found[number - 1]
    print(f"  {number} · {_when(moment.at)} · {moment.title}")
    before = found[number - 2] if number > 1 else timeline.start()
    after = timeline.at(store, moment)
    # What another program changed in between is not part of this moment.
    first = {}
    for _, name, old, _ in timeline.writes(store, before.key, moment.key):
        first.setdefault(name, old)
    for name in moment.files:
        show_diff(name, first[name], after.files[name])
    print(f"  /restore {number} · your files right after it")
    print(f"  /restore {number - 1} · your files before it")


def _save(session, name):
    from continuum_code.core import returning

    if name and returning.taken(name):
        raise ValueError(
            f'"{clean(name)}" already means something when you ask to go back. '
            "Choose another name, such as /timeline save before the redesign"
        )
    files = session.scan_project()
    if not files:
        raise ValueError("There are no text files here to keep.")
    name = timeline.save(
        session.store,
        name,
        {n: text for n, text in files.items() if n not in session.masked_files},
    )
    kept = len(files) - len(session.masked_files)
    print(f"  ✓ Saved · {clean(name)} · {_files(kept)}")
    if left := len(session.masked_files) + session.sensitive_count:
        print(f"  Not saved, they may hold keys · {_files(left)}")
    if session.pending():
        print("  The proposed changes are not part of it. They are not on disk yet.")
    room = timeline.used(session.store) / 1_000_000
    print(f"  /restore {clean(name)} · {room:.1f} of {timeline.SPACE // 1_000_000} MB")


def _forget(store, name, yes):
    row = timeline.find(store, name) if name else None
    if not row:
        raise ValueError("Which point? See their names with /timeline.")
    if not yes(f"Remove the point {clean(row['name'])}? Your files stay as they are."):
        print("  Nothing was removed.")
        return
    timeline.forget(store, row)
    print("  ✓ Removed. Your files did not change.")


def _present(session):
    files = session.scan_project()
    for name in timeline.last(session.store):
        if name not in files and name not in session.masked_files:
            try:
                text = timeline.now(session.store, name)
            except (OSError, ValueError, RuntimeError):
                continue
            if text is None or not has_secret(text):
                files[name] = text
    return timeline.State((0, 0), "now", files, True)


def _hidden(store, name):
    """There is a file on disk, and it cannot be shown."""
    try:
        text = timeline.now(store, name)
    except (OSError, ValueError, RuntimeError):
        return True
    return bool(text and has_secret(text))


def _compare(session, words):
    from continuum_code.core.app import show_diff

    store = session.store
    first, words = _state(store, words)
    if not first:
        raise ValueError(USAGE)
    if words and words[0].casefold() == "now":
        second, words = _present(session), words[1:]
    else:
        second, words = _state(store, words)
        second = second or _present(session)
    # A moment knows the files that PatchDawn wrote. A point knows every one.
    names = set(first.files) | set(second.files)
    for state in (first, second):
        if not state.point:
            names &= set(state.files)
    if words:
        names = {_pick(names, word) for word in words}
    print(f"  From {first.label} to {second.label}")
    # A file with a possible key is never shown.
    hidden = set(session.masked_files) | {
        n for n in names if n not in second.files and _hidden(store, n)
    }
    changed = [
        (name, first.files.get(name), second.files.get(name))
        for name in sorted(names - hidden)
        if first.files.get(name) != second.files.get(name)
    ]
    if not changed:
        print("  No differences.")
        return
    for name, old, new in changed:
        sign = "+" if old is None else "-" if new is None else "~"
        size = "removed" if new is None else partial.size(old, new)
        print(f"  {sign} {clean(name)} · {size}")
    if words or len(changed) <= 3:
        for name, old, new in changed:
            show_diff(name, old, new)
    else:
        print("  Add a file name to see its lines.")


# Go back ----------------------------------------------------------------------


def _ready(session):
    if session.mode == "plan":
        raise ValueError("The AI only reads now. Use /workspace before /restore.")
    if session.pending():
        raise ValueError("Decide on the waiting changes first · /apply or /discard")


def _choose(session, name, previous=False):
    """The version of one file, asking only when there are several."""
    store = session.store
    known = set(timeline.last(store))
    for row in timeline.points(store):
        known.update(timeline.paths(row))
    name = _pick(known, name)
    found = timeline.versions(store, name)
    if not found:
        print(f"  {clean(name)} is as in its only saved version. Nothing to restore.")
        return None, name
    where = found[0][0]
    if previous and timeline.went_back(store, name):
        # "The previous one" of a file that just went back can be either side.
        previous = False
    if len(found) > 1 and not previous:
        print(f"  {clean(name)} · {len(found)} saved versions, the newest first")
        current = timeline.now(store, name)
        for number, (_, stamp, title, text) in enumerate(found, 1):
            size = partial.size(current, text) if current is not None else "missing now"
            print(f"  {number} · {_when(stamp)} · {title[:60]} · {size}")
        if not session.interactive:
            raise ValueError(f"Say which moment. Try /restore {where} {clean(name)}")
        answer = view.ask("  Which one? [Enter to cancel] › ").strip()
        if not answer.isdecimal() or not 1 <= int(answer[:9]) <= len(found):
            print("  Nothing was restored.")
            return None, name
        where = found[int(answer) - 1][0]
    return _state(store, [where])[0], name


def _closed(store, step):
    """Say why PatchDawn may not write this file, or nothing."""
    if step.kind == LOCKED:
        return "it cannot be read as text"
    if any(text and has_secret(text) for text in (step.now, step.result)):
        return "it may hold a key"
    edit = {"name": step.name, "old": step.now, "new": step.result}
    try:
        validate(store.root, step.name, step.now, **_made(edit))
    except (OSError, ValueError, RuntimeError):
        return "it is protected, excluded or behind a link"
    return ""


def _plan(session, state, names, exact, yes):
    """Settle each file with the person. Nothing is written here.

    Return what can be written and the files that will not be as they were.
    """
    store, left = session.store, []
    steps = {s.name: s for s in timeline.steps(store, state, names, exact=exact)}
    theirs = [s for s in steps.values() if s.kind in (YOURS, CLASH)]
    # A file that only the person made is not part of what can be put back.
    theirs = [
        s
        for s in theirs
        if s.kind == CLASH
        or timeline.steps(store, state, [s.name], exact=True)[0].kind == BACK
    ]
    if theirs:
        for step in theirs:
            how = "in the same place" if step.kind == CLASH else "after that moment"
            gone = "removed" if step.now is None else "changed"
            print(f"  ▲ You {gone} {clean(step.name)} yourself, {how}.")
        it = "it" if len(theirs) == 1 else "them"
        if yes(f"Replace {it} too? /undo brings your version back."):
            chosen = [s.name for s in theirs]
            for step in timeline.steps(store, state, chosen, exact=True):
                steps[step.name] = step
        else:
            left += [s.name for s in theirs]
            print("  Left as you have it ·", _names(left))
    ready = []
    for step in steps.values():
        if step.kind == SAME or (step.kind != LOCKED and step.result == step.now):
            continue
        if why := _closed(store, step):
            print(f"  ▲ Left as it is · {clean(step.name)} · {why}")
            left.append(step.name)
            continue
        if step.kind == KEPT:
            print(f"  {clean(step.name)} keeps the lines you changed yourself.")
        ready.append(step)
    return ready, sorted(set(left))


def _some_parts(steps):
    """Let the person choose parts of each file. Whole files are not split."""
    items = {
        s.name: (s.now, s.result)
        for s in steps
        if s.now is not None and s.result is not None
    }
    queue, answers = partial.choose(items, restoring=True)
    kept = {part for part in queue if answers[part][0] == "keep"}
    results = {
        name: partial.select(old, new, [p for p in queue if p.path == name], kept)
        for name, (old, new) in items.items()
    }
    return {name: text for name, text in results.items() if text != items[name][0]}


def _describe(edits):
    verbs = {"bring back": [], "restore": [], "delete": []}
    for edit in edits:
        verb = (
            "delete"
            if edit["new"] is None
            else "bring back"
            if edit["old"] is None
            else "restore"
        )
        verbs[verb].append(edit["name"])
    return ", ".join(
        f"{verb} {_names(names, 5)}" for verb, names in verbs.items() if names
    )


def _yours(store, state, edits):
    """Files where an exact return also replaces what the person changed."""
    names = [edit["name"] for edit in edits]
    return [
        step.name
        for step in timeline.steps(store, state, names)
        if step.kind in (KEPT, YOURS, CLASH)
    ]


def restore(session, arg, yes):
    """Return files to a moment. Say it is done only after checking the disk."""
    from continuum_code.core.app import show_diff

    _ready(session)
    store, words = session.store, file_ops.words(arg)
    flags = set()
    while words and words[-1].casefold() in ("exact", "parts", "previous"):
        flags.add(words.pop().casefold())
    if not words:
        command(session, "", yes)
        if not session.interactive or not timeline.moments(store):
            return False
        words = file_ops.words(view.ask("  Return to which? [Enter to cancel] › "))
        if not words:
            print("  Nothing was restored.")
            return False
    state, rest = _state(store, words)
    if state:
        names = [_pick(state.files, word) for word in rest] or None
    elif len(rest) == 1:
        state, name = _choose(session, rest[0], "previous" in flags)
        if not state:
            return False
        names = [name]
    else:
        raise ValueError(RESTORE)
    print(f"  Your files as they were {state.label}")
    steps, left = _plan(session, state, names, "exact" in flags, yes)
    if not steps:
        print("  Nothing was restored." if left else "  Nothing to restore.")
        return False
    if "parts" in flags:
        texts = _some_parts(steps)
        edits = [
            {"name": s.name, "old": s.now, "new": texts[s.name], "ids": []}
            for s in steps
            if s.name in texts
        ]
        if not edits:
            print("  Nothing was restored.")
            return False
    else:
        edits = [
            {"name": s.name, "old": s.now, "new": s.result, "ids": []} for s in steps
        ]
    for edit in edits:
        show_diff(edit["name"], edit["old"], edit["new"])
    if "exact" in flags and (mine := _yours(store, state, edits)):
        print(f"  ▲ This also replaces your own changes · {_names(mine)}")
        print("  /undo brings them back. Without exact, they stay where possible.")
    if not yes(f"Go back? It will {_describe(edits)}."):
        print("  Nothing was restored.")
        return False
    return _write(session, state, edits, left)


def _write(session, state, edits, left):
    store, batch = session.store, f"restore:{uuid.uuid4().hex}"
    names = [edit["name"] for edit in edits]

    def finish():
        for row in store.active():
            if (row["id"], 0) > state.key and row["name"] in names:
                store.forget_evidence(row["id"])
        return store.record_group(edits, batch)

    store.approval = "You asked to go back"
    try:
        numbers = store.together(edits, finish)
    finally:
        store.approval = ""
        session.reset()
        session.undo = list(store.active())
    for name, number in zip(names, numbers, strict=True):
        session.log("assistant", "Restored · " + name, change_id=number, batch_id=batch)
    session.save()
    wrong = []
    for edit in edits:
        try:
            same = timeline.now(store, edit["name"]) == edit["new"]
        except (OSError, ValueError, RuntimeError):
            same = False
        if not same:
            wrong.append(edit["name"])
    if good := [name for name in names if name not in wrong]:
        print(f"  ✓ Restored and checked on disk · {_names(good, 8)}")
        print("  /undo takes it back")
    if wrong:
        print(f"  ▲ Not as expected on disk · {_names(wrong, 8)}")
    if left:
        print(f"  ▲ Not everything went back · {_names(left, 8)} stayed as it was")
    return not wrong and not left
