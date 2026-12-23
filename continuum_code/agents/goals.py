"""Project-local, user-authored plans. Accepting a plan grants no permissions."""

import graphlib
import json
from dataclasses import dataclass

from continuum_code.security.exclusions import Exclusions, canonical
from continuum_code.workspace.workspace import (
    PROTECTED,
    clean,
    has_secret,
    redact,
    safe_name,
    snapshot,
)

MAX_STEPS = 8
USAGE = "/goal [page] · /goal new OBJECTIVE · /goal show|accept|cancel ID"


@dataclass(frozen=True)
class Step:
    text: str
    paths: tuple[str, ...] = ()
    deps: tuple[int, ...] = ()


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS goals(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, goal TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('draft','active','cancelled','done')),
        call_limit INTEGER NOT NULL DEFAULT 12, calls_used INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS active_goal
                  ON goals(project) WHERE state='active'""")
    db.execute("CREATE INDEX IF NOT EXISTS project_goals ON goals(project,id)")
    db.execute("""CREATE TABLE IF NOT EXISTS goal_steps(
        goal INTEGER NOT NULL REFERENCES goals(id), position INTEGER NOT NULL,
        text TEXT NOT NULL, paths TEXT NOT NULL, deps TEXT NOT NULL,
        task INTEGER UNIQUE REFERENCES tasks(id), checked TEXT,
        PRIMARY KEY(goal,position))""")


def _text(value):
    if (
        not isinstance(value, str)
        or not value.isprintable()
        or not 1 <= len(value) <= 500
        or not value.strip()
    ):
        raise ValueError("Enter 1–500 visible characters.")
    if has_secret(value):
        raise ValueError("Remove credentials from the plan.")
    return value.strip()


def _order(steps):
    graph = {}
    for pos, step in enumerate(steps, 1):
        if any(type(d) is not int or not 1 <= d <= len(steps) for d in step.deps):
            raise ValueError(f"Step {pos} must refer to step numbers in this plan.")
        if len(set(step.deps)) != len(step.deps):
            raise ValueError(f"Duplicate dependency in step {pos}.")
        graph[pos] = step.deps
    try:
        return tuple(graphlib.TopologicalSorter(graph).static_order())
    except graphlib.CycleError:
        raise ValueError("Dependency cycle. Check the step numbers.") from None


def create(store, goal, steps):
    title = _text(goal)
    if not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"Enter 1–{MAX_STEPS} steps.")
    _order(steps)
    exclusions = Exclusions(store.root)
    rows = []
    for step in steps:
        if any(
            not isinstance(p, str)
            or not safe_name(p)
            or PROTECTED.search(p)
            or exclusions.blocked(p)
            for p in step.paths
        ):
            raise ValueError("Invalid, protected or excluded plan path.")
        if len({canonical(p) for p in step.paths}) != len(step.paths):
            raise ValueError("Duplicate path in step.")
        rows.append((_text(step.text), json.dumps(step.paths), json.dumps(step.deps)))
    with store.exclusive(), store.db:
        number = store.db.execute(
            "INSERT INTO goals(project,goal,state) VALUES(?,?,'draft')",
            (store.key, title),
        ).lastrowid
        store.db.executemany(
            "INSERT INTO goal_steps(goal,position,text,paths,deps) VALUES(?,?,?,?,?)",
            ((number, i, *row) for i, row in enumerate(rows, 1)),
        )
    return number


def _find(store, number):
    row = store.db.execute(
        "SELECT * FROM goals WHERE project=? AND id=?", (store.key, number)
    ).fetchone()
    if not row:
        raise ValueError("Goal not found in this project.")
    return row


def accept(store, number):
    with store.exclusive(), store.db:
        if _find(store, number)["state"] != "draft":
            raise ValueError("Only drafts can be accepted.")
        if store.db.execute(
            "SELECT 1 FROM goals WHERE project=? AND state='active'", (store.key,)
        ).fetchone():
            raise ValueError("This project already has an active goal. Draft retained.")
        store.db.execute(
            "UPDATE goals SET state='active' WHERE project=? AND id=?",
            (store.key, number),
        )


def cancel(store, number):
    with store.exclusive(), store.db:
        if _find(store, number)["state"] not in ("draft", "active"):
            raise ValueError("This goal has already ended.")
        store.db.execute(
            "UPDATE goals SET state='cancelled' WHERE project=? AND id=?",
            (store.key, number),
        )


def step_state(
    dependencies, task=None, changes=(), *, files=None, checked=None, current=None
):
    """Pure. The caller supplies the observed task status and current tree digest."""
    blocked = any(state != "done" for state in dependencies)
    if task is None:
        return "blocked" if blocked else "ready"
    state = task["state"]
    if state in ("cancelled", "reverted"):
        return state
    if blocked:
        return "stale" if task["step"] == "applied" else "blocked"
    if state == "running":
        return state
    if state != "completed" or task["step"] != "applied":
        return "paused"
    if not changes:
        return "needs check"
    if files is None or any(
        c["state"] != "applied"
        or c["name"] not in files
        or files[c["name"]] != c["new"]
        for c in changes
    ):
        return "stale"
    return "done" if checked and checked == current else "needs check"


def show(store, number):
    goal = _find(store, number)
    rows = store.db.execute(
        "SELECT * FROM goal_steps WHERE goal=? ORDER BY position", (number,)
    ).fetchall()
    steps = [
        Step(r["text"], json.loads(r["paths"]), json.loads(r["deps"])) for r in rows
    ]
    states = {}
    files = current = None
    for pos in _order(steps):
        row = rows[pos - 1]
        task, changes = None, ()
        if row["task"] is not None:
            from continuum_code.agents.team import fingerprint
            from continuum_code.core import tasks

            saved = tasks.find(store, row["task"])
            task = dict(saved, state=tasks.status(saved))
            changes = store.db.execute(
                """SELECT c.name,c.new,c.state FROM changes c
                JOIN batches b ON b.change_id=c.id WHERE c.project=? AND b.batch=?""",
                (store.key, f"task:{row['task']}"),
            ).fetchall()
            if changes and files is None:
                files = snapshot(store.root)
                current = fingerprint(files)
        states[pos] = step_state(
            [states[d] for d in steps[pos - 1].deps],
            task,
            changes,
            files=files,
            checked=row["checked"],
            current=current,
        )
        if goal["state"] == "cancelled" and task is None:
            states[pos] = "cancelled"
    lines = [
        f"Goal {number} · {goal['state']} · {goal['goal']}",
        f"Planning only · no execution or permissions · calls {goal['calls_used']}/{goal['call_limit']}",
    ]
    for pos, step in enumerate(steps, 1):
        lines.append(f"  {pos}. [{states[pos]}] {step.text}")
        if step.paths:
            lines.append("     Files · " + ", ".join(step.paths))
        if step.deps:
            lines.append("     Depends on · " + ", ".join(map(str, step.deps)))
    return "\n".join(clean(redact(line)) for line in lines)


def _items(value):
    return tuple(item.strip() for item in value.split(",")) if value.strip() else ()


def command(store, arg, ask, yes):
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not arg or (arg.isascii() and arg.isdigit() and len(arg) <= 9 and int(arg)):
        page = int(arg or 1)
        print("  Planning only ·", USAGE)
        rows = store.db.execute(
            """SELECT id,state,goal FROM goals WHERE project=?
                ORDER BY id DESC LIMIT 20 OFFSET ?""",
            (store.key, (page - 1) * 20),
        ).fetchall()
        for row in rows:
            print(f"  {row['id']} · {row['state']} ·", clean(redact(row["goal"])))
        if not rows:
            print("  No goals on this page.")
        return
    if action == "new":
        _text(value)
        steps = []
        for i in range(1, MAX_STEPS + 1):
            text = ask(f"Step {i} [Enter to finish] › ").strip()
            if not text:
                break
            _text(text)
            paths = _items(ask("Files [optional, comma-separated] › "))
            deps = _items(
                ask("Depends on [optional, step numbers separated by commas] › ")
            )
            if any(not d.isascii() or not d.isdigit() or len(d) > 1 for d in deps):
                raise ValueError("Enter step numbers from 1 to 8.")
            steps.append(Step(text, paths, tuple(map(int, deps))))
        if not steps:
            print("  No goal saved.")
            return
        number = create(store, value, steps)
    elif (
        action in ("show", "accept", "cancel")
        and value.isascii()
        and value.isdigit()
        and len(value) <= 18
    ):
        number = int(value)
    else:
        raise ValueError("Planning only. Use " + USAGE)
    print(show(store, number))
    if action in ("new", "accept"):
        if yes("Accept this plan without executing steps or granting permissions?"):
            accept(store, number)
            print(f"  Goal {number} active. No steps executed.")
        elif action == "new":
            print(f"  Saved as draft · /goal accept {number}")
    elif action == "cancel" and yes("Cancel this plan and keep its history?"):
        cancel(store, number)
        print(f"  Goal {number} cancelled.")
