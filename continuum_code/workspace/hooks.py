"""Your own follow-up commands, such as a formatter after applying a change.

A hook runs in the same offline copy as the tests. What it changes comes back as
a diff, so it never writes to the project by itself.
"""

import json
import time
from pathlib import Path

from continuum_code.core import witness
from continuum_code.execution import dependencies, diagnostics, project_tests
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace import restore
from continuum_code.workspace.workspace import clean, ends, has_secret, redact

USAGE = (
    "Use /hook, /hook add COMMAND {files}, /hook run, /hook on|off N or /hook remove N."
)
LIMIT, MOST = 120, 8
FILES = "{files}"


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS hooks(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, created REAL NOT NULL,
        request TEXT NOT NULL, identity TEXT NOT NULL, enabled INTEGER NOT NULL)""")


def rows(store):
    return store.db.execute(
        "SELECT * FROM hooks WHERE project=? ORDER BY id", (store.key,)
    ).fetchall()


def _plan(session, request):
    """Resolve without file names, which change on every run."""
    words = [w for w in request if w != FILES]
    if words[0] == "ruff":
        program = diagnostics._ruff_program(session.root)
        if program is None:
            raise ValueError("Ruff was not found in the project or on this Mac.")
        extra, omitted = dependencies.extras(session.root, session.files)
        argv = (str(program), *words[1:])
        return dependencies.Plan(
            "ruff",
            argv,
            program,
            t("installed Ruff"),
            {"command": argv, "executable": dependencies._program(program)},
            executables=(program,),
            env={"RUFF_NO_CACHE": "true"},
            extras=extra,
            notes=(t("Not copied · ") + ", ".join(omitted),) if omitted else (),
        )
    return dependencies.resolve(session.root, session.files, words)


def _text(row):
    return clean(redact(" ".join(json.loads(row["request"]))))


def add(session, text, yes):
    if len(rows(session.store)) >= MOST:
        raise ValueError(f"A project can have up to {MOST} hooks.")
    # The placeholder is one word, so quoting and shells never see a file name.
    request = dependencies.parse(text.replace(FILES, "PATCHDAWNFILES"))
    request = [FILES if w == "PATCHDAWNFILES" else w for w in request]
    if request.count(FILES) > 1 or request[0] == FILES:
        raise ValueError(USAGE)
    plan = _plan(session, request)
    lines = [
        t("Hook · runs after you apply changes"),
        *project_tests.details(session, plan),
        "  Files       "
        + (
            t("added at the end of the command")
            if FILES in request
            else t("not passed")
        ),
        "",
        t("  It runs offline in a temporary copy, for up to 2 minutes. If it"),
        t("  changes the files you applied, you see the diff and decide."),
    ]
    console_view.details([clean(redact(line)) for line in lines])
    if not yes(t("Run this command after every /apply in this project?")):
        print(t("  Not added. Nothing ran."))
        return
    again = _plan(session, request)
    if project_tests._identity(again) != project_tests._identity(plan):
        raise ValueError("The command changed during confirmation. Nothing approved.")
    with session.store.exclusive(), session.store.db as db:
        db.execute(
            "INSERT INTO hooks(project,created,request,identity,enabled) "
            "VALUES(?,?,?,?,1)",
            (
                session.store.key,
                time.time(),
                json.dumps(request),
                json.dumps(project_tests._identity(plan)),
            ),
        )
    print(t("  ✓ Hook added"))


def _run(session, row, names):
    """Return the new text of the given files. The project is not touched."""
    request = json.loads(row["request"])
    plan = _plan(session, request)
    if project_tests._identity(plan) != json.loads(row["identity"]):
        raise ValueError(
            "The program or its packages changed since you approved it. Nothing ran. "
            f"Use /hook remove {row['id']} and add it again."
        )
    if FILES in request:
        # A leading ./ keeps a file name from being read as an option.
        plan = dependencies.replace(
            plan, argv=(*plan.argv, *("./" + name for name in names))
        )
    tree = session.scan_project()
    found = {}

    def collect(project):
        for name in names:
            path = project / name
            # A program could replace a folder with a link to somewhere else.
            if path.parent.resolve() != project.resolve() / Path(name).parent:
                continue
            data = dependencies._bytes(path, 2_000_000)
            if data is not None:
                found[name] = data.decode()

    code, output = project_tests.execute(plan, tree, LIMIT, "Hook", collect)
    witness.note(
        "runs", what="hook " + _text(row), passed=code == 0, detail=f"exit {code}"
    )
    if code:
        console_view.details(ends(output, 1500).splitlines())
        raise ValueError(f"Exit status {code}. The applied files stay as they are.")
    return {n: (tree[n], t) for n, t in found.items() if t != tree.get(n)}


def after_apply(session, names, yes):
    """Offer each hook's changes. A failure never affects what was applied."""
    from continuum_code.core.app import show_diff

    active = [row for row in rows(session.store) if row["enabled"]]
    batch = restore.batch(session.store, names) if active else None
    for row in active:
        try:
            present = [n for n in names if (session.root / n).is_file()]
            if not present:
                return
            print(t("  › hook ·"), _text(row))
            changed = _run(session, row, present)
            if not changed:
                print(t("  ✓ No further changes"))
                continue
            if any(has_secret(new) for _, new in changed.values()):
                raise ValueError("The result seems to contain a key. Not applied.")
            for name, (old, new) in changed.items():
                show_diff(name, old, new)
            if not yes(t("Apply the hook's changes too?")):
                print(t("  Kept without the hook's changes"))
                continue
            for name, (old, new) in changed.items():
                session.store.approval = "You approved what your hook changed"
                # The same operation, so one /undo takes both back.
                session.store.batch = batch
                try:
                    session.store.commit(name, old, new)
                finally:
                    session.store.approval, session.store.batch = "", None
                if event := session.store.applied_event():
                    session.history.append(event)
                for tree in (session.base, session.files):
                    if tree.get(name) == old:
                        tree[name] = new
                print(t("  ✓ Applied"), clean(name))
            session.undo = list(session.store.active())
            session.save()
            print(t("  The tests did not see this last change · /test to repeat them"))
        except (OSError, ValueError) as exc:
            print(t("  ▲ Hook ·"), clean(redact(said(exc))))


def command(session, text, yes):
    action, _, value = text.partition(" ")
    value = value.strip()
    if not text:
        found = rows(session.store)
        for row in found:
            state = "on" if row["enabled"] else "off"
            print(
                t(
                    "  {id} · {state} · after apply · {row}",
                    id=row["id"],
                    state=said(state),
                    row=_text(row),
                )
            )
        if not found:
            print(
                t("  No hooks. A hook is a command that runs after you apply changes.")
            )
        if not getattr(session, "interactive", False):
            print("  " + said(USAGE))
    elif action == "add" and value:
        add(session, value, yes)
    elif action == "run" and not value:
        if session.pending():
            raise ValueError("Use /apply or /discard first.")
        last = [row["name"] for row in session.store.last_batch()]
        if not last:
            raise ValueError("No applied files in this chat yet.")
        after_apply(session, list(dict.fromkeys(last)), yes)
    elif action in ("on", "off", "remove") and value.isdecimal():
        if not any(row["id"] == int(value) for row in rows(session.store)):
            raise ValueError("Unknown hook. See /hook.")
        with session.store.exclusive(), session.store.db as db:
            if action == "remove":
                db.execute(
                    "DELETE FROM hooks WHERE id=? AND project=?",
                    (int(value), session.store.key),
                )
            else:
                db.execute(
                    "UPDATE hooks SET enabled=? WHERE id=? AND project=?",
                    (int(action == "on"), int(value), session.store.key),
                )
        print("  ✓", {"remove": "Removed"}.get(action, action.capitalize()))
    else:
        raise ValueError(USAGE)
