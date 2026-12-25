"""Your own test cases, made from fixes that were proven in this project.

A case keeps the request, the files before the fix and the tests that failed
before and pass after. It is only saved when you ask, and stays on this computer.
Its results are kept apart from the 30 fixed tasks of /eval.
"""

import json
import re
import time
from dataclasses import dataclass

from continuum_code.execution import runner
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import plural, said, t
from continuum_code.workspace import project_map
from continuum_code.workspace.project_index import Index
from continuum_code.workspace.workspace import (
    clean,
    has_secret,
    is_masked,
    redact,
)

USAGE = (
    "Use /eval case, /eval case add [NAME], /eval case run [MODEL], "
    "/eval case show N or /eval case forget N."
)
MAX_FILES, MAX_TEXT, MAX_CASES = 40, 200_000, 50


@dataclass(frozen=True)
class Case:
    id: int
    name: str
    prompt: str
    files: dict
    checks: dict

    def overlay(self):
        return self.checks


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS eval_cases(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
        name TEXT NOT NULL, created REAL NOT NULL, prompt TEXT NOT NULL,
        files TEXT NOT NULL, checks TEXT NOT NULL, UNIQUE(project,name))""")
    db.execute("""CREATE TABLE IF NOT EXISTS eval_case_runs(
        id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL,
        created REAL NOT NULL, version TEXT NOT NULL, provider TEXT NOT NULL,
        model TEXT NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL,
        settings TEXT NOT NULL)""")


def cases(store):
    rows = store.db.execute(
        "SELECT * FROM eval_cases WHERE project=? ORDER BY id", (store.key,)
    )
    return [
        Case(
            row["id"],
            row["name"],
            row["prompt"],
            json.loads(row["files"]),
            json.loads(row["checks"]),
        )
        for row in rows
    ]


def latest(store):
    """Newest result of each case and model in this project."""
    return store.db.execute(
        """SELECT r.* FROM eval_case_runs r JOIN eval_cases c ON c.id=r.case_id
           WHERE c.project=? AND r.id IN(SELECT max(id) FROM eval_case_runs
           GROUP BY case_id,provider,model) ORDER BY r.case_id""",
        (store.key,),
    ).fetchall()


def versus(store, provider, first, second):
    """Compare two models only on the cases that both tried."""
    done = {}
    for row in latest(store):
        if row["provider"] == provider:
            done.setdefault(row["model"], {})[row["case_id"]] = row["state"]
    a, b = done.get(first, {}), done.get(second, {})
    both = a.keys() & b.keys()
    if both:
        x, y = (sum(run[i] == "pass" for i in both) for run in (a, b))
        yield t(
            "  Your own cases · A {x}/{both} · B {y}/{both}", x=x, both=len(both), y=y
        )


def _change(session):
    """The files before and after the pending or last applied change."""
    if pending := session.pending():
        return dict(session.base), dict(session.files), set(pending), None
    rows = session.store.last_batch()
    if not rows:
        raise ValueError(
            "Nothing to learn from yet. Fix something, run /test, then use this."
        )
    after = dict(session.base)
    before, seen = dict(after), set()
    for row in rows:
        name = row["name"]
        if name not in seen and after.get(name) != row["new"]:
            raise ValueError(
                f"{clean(name)} changed after the fix, so it cannot be proven."
            )
        seen.add(name)
        if row["old"] is None:
            before.pop(name, None)
        else:
            before[name] = row["old"]
    return before, after, seen, {row["id"] for row in rows}


def _request(history, applied):
    end = len(history)
    if applied:
        end = next(
            (i for i, item in enumerate(history) if item.get("change_id") in applied),
            end,
        )
    for item in reversed(history[:end]):
        if item["role"] == "user" and item.get("kind") in ("request", "goal_request"):
            return item["content"].strip()
    raise ValueError("The request behind this change is not in this chat.")


def _closure(found, starts):
    seen, queue = set(starts), list(starts)
    while queue:
        for name in found.links.get(queue.pop(), {}):
            if name not in seen:
                seen.add(name)
                queue.append(name)
    return seen


def _needed(after, changed, tests):
    """Changed code, tests that reach it, and what those files import."""
    index = Index()
    found = project_map.build(after, index)
    code = [n for n in changed if n in after and n not in tests]
    near = project_map.reach(found, code)
    useful = {n for n in tests if n in near or n in changed} or set(tests)
    keep = _closure(found, [*code, *useful])
    for name in list(keep):
        # Python packages need the __init__.py of every folder above.
        parts = name.split("/")[:-1]
        for size in range(1, len(parts) + 1):
            keep.add("/".join([*parts[:size], "__init__.py"]))
    keep |= {"go.mod", "package.json", "Cargo.toml", "tsconfig.json"}
    return keep & after.keys(), useful


def _proves(before, after, checks):
    """The same tests must fail on the old files and pass on the new ones."""
    good, _ = runner.test({**after, **checks})
    if not good:
        return False
    old, log = runner.test({**before, **checks})
    return not old and "No tests ran" not in log


def build(session):
    """Return the request, the old files and the tests of a proven fix."""
    before, after, changed, applied = _change(session)
    prompt = _request(session.history, applied)
    tests = runner.scripts(after)
    if not tests:
        raise ValueError("A case needs a test. PatchDawn can write one if you ask it.")
    if changed <= tests.keys():
        raise ValueError("This change only touches tests, so there is no fix to learn.")
    keep, useful = _needed(after, changed, tests)
    for names in (keep, set(after) | set(before)):
        checks = {n: tests[n] for n in useful}
        # A new or edited test would give the answer away, so it stays hidden.
        old = {
            n: before[n]
            for n in names | (changed & before.keys())
            if n in before and not (n in tests and before[n] != after.get(n))
        }
        new = {n: after[n] for n in names if n in after}
        texts = [prompt, *old.values(), *checks.values()]
        if len(old) + len(checks) > MAX_FILES or sum(map(len, texts)) > MAX_TEXT:
            break
        for name, text in {**old, **checks}.items():
            if is_masked(text) or has_secret(text):
                raise ValueError(
                    f"{clean(name)} may contain a password or key. No case saved."
                )
        if has_secret(prompt):
            raise ValueError("The request may contain a password. No case saved.")
        if _proves(old, new, checks):
            return prompt, old, checks
    raise ValueError(
        "These tests do not fail before the fix and pass after it, or the case is "
        "too large. No case saved."
    )


def add(session, name, yes):
    store = session.store
    if len(cases(store)) >= MAX_CASES:
        raise ValueError(f"This project has {MAX_CASES} cases. Forget one first.")
    if not yes(
        t("Run the tests before and after your last fix, in restricted copies?")
    ):
        return
    prompt, files, checks = build(session)
    print(t("  ✓ Proven · the tests fail before the fix and pass after it"))
    if not name:
        words = re.findall(r"\w+", redact(prompt).casefold())
        name = "-".join(words[:5])[:40] or "case"
    if not re.fullmatch(r"[\w-]{1,40}", name):
        raise ValueError("Use a name of up to 40 letters, numbers and hyphens.")
    if any(case.name == name for case in cases(store)):
        raise ValueError(f"There is already a case named {name}. Add another name.")
    print(t("  Request ·"), view.fit(clean(redact(prompt)).replace("\n", " "), 200))
    print(t("  Old files ·"), clean(", ".join(sorted(files))))
    print(t("  Tests ·"), clean(", ".join(sorted(checks))))
    if hidden := sorted(checks.keys() - files.keys()):
        print(t("  Hidden from the model ·"), clean(", ".join(hidden)))
    if not yes(t("Save this copy on this computer as the case {name}?", name=name)):
        print(t("  Nothing saved."))
        return
    with store.db:
        number = store.db.execute(
            "INSERT INTO eval_cases(project,name,created,prompt,files,checks)"
            " VALUES(?,?,?,?,?,?)",
            (
                store.key,
                name,
                time.time(),
                prompt,
                json.dumps(files),
                json.dumps(checks),
            ),
        ).lastrowid
    print(
        t(
            "  ✓ Case {number} saved · /eval case run to try a model with it",
            number=number,
        )
    )


def run(session, value, yes):
    from continuum_code.models import evaluation
    from continuum_code.models.providers import LOCAL, Model, models
    from continuum_code.terminal.terminal_ui import VERSION

    store, model = session.store, session.model
    if model.provider not in LOCAL:
        raise ValueError("Evaluation requires a local model. Use /setup.")
    if value:
        model = Model(model.provider, value)
    if model.name not in models(model.provider):
        raise ValueError("That model is not available on the local server.")
    found = cases(store)
    if not found:
        raise ValueError("No cases yet. Fix something, then use /eval case add.")
    print(t("  The model gets copies. Your project files are not changed."))
    if not yes(
        plural(
            len(found),
            "Try {name} on {count} saved case, up to {minutes} min?",
            "Try {name} on {count} saved cases, up to {minutes} min?",
            name=clean(model.name),
            minutes=evaluation.MINUTES,
        )
    ):
        return
    results, seconds, _, _, settings = evaluation.run(session, model, found)
    settings.pop("attempt_history", None)
    with store.db:
        store.db.executemany(
            """INSERT INTO eval_case_runs(case_id,created,version,provider,model,
               state,attempts,settings) VALUES(?,?,?,?,?,?,?,?)""",
            [
                (
                    case.id,
                    time.time(),
                    VERSION,
                    model.provider,
                    model.name,
                    *results[case.name],
                    json.dumps(settings, sort_keys=True),
                )
                for case in found
            ],
        )
    print(
        t(
            "  {results}/{found} of your cases solved · {seconds:.0f} s · kept apart from the 30 fixed tasks",
            results=evaluation.passed(results),
            found=len(found),
            seconds=seconds,
        )
    )


def command(session, arg, yes):
    from continuum_code.models import evaluation

    store = session.store
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not action:
        found = cases(store)
        if not found:
            print(t("  No cases in this project. After a fix that passes its tests,"))
            print(t("  /eval case add keeps it to try other models with it."))
            return
        results = {}
        for row in latest(store):
            state = said(
                "solved" if row["state"] == "pass" else evaluation.REASONS[row["state"]]
            )
            results.setdefault(row["case_id"], []).append(
                f"{clean(redact(row['model']))} · {state}"
            )
        for case in found:
            print(
                t(
                    "  {id} {name} · {files} files",
                    id=case.id,
                    name=case.name,
                    files=len(case.files),
                )
            )
            for line in results.get(case.id, [t("not tried yet")]):
                print("    " + line)
        print(t("  /eval case run · /eval case show N · /eval case forget N"))
    elif action == "add":
        add(session, value, yes)
    elif action == "run":
        run(session, value, yes)
    elif action in ("show", "forget") and value.isascii() and value.isdigit():
        case = next((c for c in cases(store) if c.id == int(value)), None)
        if case is None:
            raise ValueError("No case with that number here. Use /eval case.")
        if action == "show":
            lines = [
                t("  Case {id} · {name}", id=case.id, name=case.name),
                t("  Request · ") + case.prompt,
            ]
            for label, files in (("Old", case.files), ("Test", case.checks)):
                for name, text in sorted(files.items()):
                    lines += [f"  {label} · {name}", *text.splitlines()]
            view.details([redact(clean(line)) for line in lines])
        elif yes(t("Erase case {name} and its results?", name=case.name)):
            with store.db:
                store.db.execute(
                    "DELETE FROM eval_case_runs WHERE case_id=?", (case.id,)
                )
                store.db.execute("DELETE FROM eval_cases WHERE id=?", (case.id,))
            print(t("  ✓ Case erased. Your project was not changed."))
    else:
        raise ValueError(USAGE)
