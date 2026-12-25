"""Project-local, user-authored plans. Accepting a plan grants no permissions."""

import graphlib
import json
from contextlib import contextmanager
from dataclasses import dataclass

from continuum_code.memory import project_memory
from continuum_code.security.exclusions import Exclusions, canonical
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import (
    PROTECTED,
    clean,
    has_secret,
    redact,
    safe_name,
    snapshot,
)

MAX_STEPS = 8
MAX_CALLS = 48
USAGE = "/goal [page] · /goal new OBJECTIVE · /goal draft OBJECTIVE · /goal template · /goal edit ID · /goal show|accept|next|verify|cancel ID · /goal auto ID [MINUTES] · /goal retry ID STEP · /goal budget ID CALLS · /goal link ID STEP DECISION"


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

    db.execute("""CREATE TABLE IF NOT EXISTS goal_context(
        goal INTEGER NOT NULL, position INTEGER NOT NULL, decisions TEXT NOT NULL,
        evidence INTEGER, PRIMARY KEY(goal,position))""")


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


def _rows(store, steps):
    """Validate steps from any source before they reach the database."""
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
    return rows


def _insert(db, number, rows):
    db.executemany(
        "INSERT INTO goal_steps(goal,position,text,paths,deps) VALUES(?,?,?,?,?)",
        ((number, i, *row) for i, row in enumerate(rows, 1)),
    )


def create(store, goal, steps):
    title = _text(goal)
    rows = _rows(store, steps)
    with store.exclusive(), store.db:
        number = store.db.execute(
            "INSERT INTO goals(project,goal,state) VALUES(?,?,'draft')",
            (store.key, title),
        ).lastrowid
        _insert(store.db, number, rows)
    return number


def edit(store, number, ask, yes):
    """Edit a draft step by step. Nothing is saved before the final question."""
    if _find(store, number)["state"] != "draft":
        raise ValueError("Only drafts can be edited.")
    _, original, _ = inspect_steps(store, number)
    steps = []
    print(t("  Enter keeps each value. A single hyphen clears files or dependencies."))
    for pos, step in enumerate(original, 1):
        text = ask(
            t("Step {pos} [{value}] › ", pos=pos, value=clean(redact(step.text)))
        ).strip()
        paths = ask(
            t("Files [{value}] › ", value=clean(", ".join(step.paths)) or "none")
        ).strip()
        deps = ask(
            t("Depends on [{value}] › ", value=", ".join(map(str, step.deps)) or "none")
        ).strip()
        steps.append(
            Step(
                _text(text) if text else step.text,
                step.paths if not paths else () if paths == "-" else _items(paths),
                step.deps if not deps else () if deps == "-" else _numbers(deps),
            )
        )
    while len(steps) < MAX_STEPS:
        text = ask(
            t("New step {value} [Enter to finish] › ", value=len(steps) + 1)
        ).strip()
        if not text:
            break
        paths = _items(ask(t("Files [optional, comma-separated] › ")))
        deps = _numbers(
            ask(t("Depends on [optional, step numbers separated by commas] › "))
        )
        steps.append(Step(_text(text), paths, deps))
    rows = _rows(store, steps)
    if not yes(
        t(
            "Save these {steps} steps in draft {number}?",
            steps=len(steps),
            number=number,
        )
    ):
        print(t("  Draft unchanged."))
        return
    with store.exclusive(), store.db:
        # Another terminal may have accepted or edited it during the questions.
        if (
            _find(store, number)["state"] != "draft"
            or inspect_steps(store, number)[1] != original
        ):
            raise ValueError("Draft changed in another terminal. Review /goal.")
        store.db.execute("DELETE FROM goal_steps WHERE goal=?", (number,))
        _insert(store.db, number, rows)
    print(t("  Draft saved."))


def _find(store, number):
    row = store.db.execute(
        "SELECT * FROM goals WHERE project=? AND id=?", (store.key, number)
    ).fetchone()
    if not row:
        raise ValueError("Goal not found in this project.")
    return row


def _context(store, number):
    title = _find(store, number)["goal"]
    rows = project_memory.current(store)
    return {
        r["position"]: project_memory.plan_context(rows, title, r["text"])
        for r in store.db.execute(
            "SELECT position,text FROM goal_steps WHERE goal=?", (number,)
        )
    }


def _previous(store, number):
    return {
        r["position"]: r
        for r in store.db.execute("SELECT * FROM goal_context WHERE goal=?", (number,))
    }


def accept(store, number):
    project_memory.records(store)
    with store.exclusive(), store.db:
        if _find(store, number)["state"] != "draft":
            raise ValueError("Only drafts can be accepted.")
        if store.db.execute(
            "SELECT 1 FROM goals WHERE project=? AND state='active'", (store.key,)
        ).fetchone():
            raise ValueError("This project already has an active goal. Draft retained.")
        store.db.executemany(
            "INSERT INTO goal_context(goal,position,decisions) VALUES(?,?,?)",
            (
                (number, pos, json.dumps(ids))
                for pos, (ids, _) in _context(store, number).items()
            ),
        )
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
    if blocked and (
        task["step"] != "applied" or set(dependencies) - {"done", "needs check"}
    ):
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
    # An applied step can itself outdate the check of its dependency. Both then
    # wait for the same new check.
    if blocked:
        return "needs check"
    return "done" if checked and checked == current else "needs check"


def obstacle(goal, states):
    """Explain why an active plan cannot advance, or return an empty string."""
    if goal["state"] != "active":
        return ""
    replace = f"/goal cancel {goal['id']}, then /goal new with the remaining steps."
    for pos, state in states.items():
        if state in ("cancelled", "reverted"):
            return f"Step {pos} is {state}. Use /goal retry {goal['id']} {pos}, or {replace}"
    for pos, state in states.items():
        if state == "stale":
            return (
                f"Step {pos} is stale. Its files or decisions changed. "
                f"Restore them, or use {replace}"
            )
    if goal["calls_used"] >= goal["call_limit"] and set(states.values()) - {
        "done",
        "needs check",
    }:
        used = goal["calls_used"]
        more = (
            f"Raise it with /goal budget {goal['id']} CALLS (up to {MAX_CALLS}), or use "
            if used < MAX_CALLS
            else "Use "
        )
        return (
            f"Plan call budget exhausted ({used}/{goal['call_limit']}). {more}{replace}"
        )
    return ""


def inspect_steps(store, number):
    goal = _find(store, number)
    rows = store.db.execute(
        "SELECT * FROM goal_steps WHERE goal=? ORDER BY position", (number,)
    ).fetchall()
    steps = [
        Step(r["text"], tuple(json.loads(r["paths"])), tuple(json.loads(r["deps"])))
        for r in rows
    ]
    from continuum_code.agents.team import fingerprint
    from continuum_code.core import tasks

    states = {}
    observations = {}
    files = current = None
    # Replay the journal backwards so a later step may legitimately edit
    # the same file, but unrelated edits still invalidate the chain.
    for row in sorted((r for r in rows if r["task"]), key=lambda r: -r["task"]):
        saved = tasks.find(store, row["task"])
        task = dict(saved, state=tasks.status(saved))
        changes = store.db.execute(
            """SELECT c.name,c.old,c.new,c.state FROM changes c
            JOIN batches b ON b.change_id=c.id WHERE c.project=? AND b.batch=?
            ORDER BY c.id DESC""",
            (store.key, f"task:{row['task']}"),
        ).fetchall()
        if changes and files is None:
            files = snapshot(store.root)
            current = fingerprint(files)
        observed = {c["name"]: files.get(c["name"]) for c in changes}
        observations[row["position"]] = (task, changes, observed)
        for change in changes:
            name = change["name"]
            if change["state"] == "applied" and files.get(name) == change["new"]:
                files[name] = change["old"]
    previous = _previous(store, number)
    current_context = _context(store, number)
    for pos in _order(steps):
        row = rows[pos - 1]
        task, changes, observed = observations.get(pos, (None, (), None))
        states[pos] = step_state(
            [states[d] for d in steps[pos - 1].deps],
            task,
            changes,
            files=observed,
            checked=row["checked"],
            current=current,
        )
        ids, conflicts = current_context[pos]
        if goal["state"] == "active" and states[pos] in ("ready", "blocked", "paused"):
            if pos in previous and json.loads(previous[pos]["decisions"]) != ids:
                states[pos] = "stale"
            elif conflicts:
                states[pos] = "conflict"
        if goal["state"] == "cancelled" and task is None:
            states[pos] = "cancelled"
    return goal, steps, states


def show(store, number):
    project_memory.records(store)
    goal, steps, states = inspect_steps(store, number)
    status = goal["state"]
    if status == "done" and set(states.values()) != {"done"}:
        status = t("previously completed · review changes")
    lines = [
        t(
            "Goal {number} · {status} · {goal}",
            number=number,
            status=said(status),
            goal=goal["goal"],
        ),
        t(
            "No standing permissions · calls {calls_used}/{call_limit}",
            calls_used=goal["calls_used"],
            call_limit=goal["call_limit"],
        ),
    ]
    if reason := obstacle(goal, states):
        lines.append(t("Blocked · ") + said(reason))
    contexts = _context(store, number)
    previous = _previous(store, number)
    for pos, step in enumerate(steps, 1):
        lines.append(f"  {pos}. [{said(states[pos])}] {step.text}")
        ids, conflicts = contexts[pos]
        if conflicts:
            lines.append(
                t("     Decision conflict · /memory project · ")
                + ", ".join(map(str, conflicts))
            )
        if (
            states[pos] == "done"
            and status != "cancelled"
            and not conflicts
            and pos in previous
        ):
            saved = previous[pos]
            eligible = sorted(set(ids).intersection(json.loads(saved["decisions"])))
            if saved["evidence"] in eligible:
                lines.append(
                    t(
                        "     Verified evidence for decision {evidence}",
                        evidence=saved["evidence"],
                    )
                )
            elif eligible:
                lines.append(
                    t(
                        "     Link evidence · /goal link {number} {pos} {value}",
                        number=number,
                        pos=pos,
                        value=eligible[0],
                    )
                )
        if step.paths:
            lines.append(t("     Files · ") + ", ".join(step.paths))
        link = store.db.execute(
            "SELECT task FROM goal_steps WHERE goal=? AND position=?", (number, pos)
        ).fetchone()[0]
        if link:
            lines.append(t("     Task {link} · /tasks", link=link))
        if step.deps:
            lines.append(t("     Depends on · ") + ", ".join(map(str, step.deps)))
    return "\n".join(clean(redact(line)) for line in lines)


def budget(store, number, limit, yes):
    goal = _find(store, number)
    if goal["state"] not in ("draft", "active"):
        raise ValueError("This goal has already ended.")
    if goal["state"] == "active" and not yes(
        t(
            "Change the call limit of active goal {number} from {call_limit} to {limit}?",
            number=number,
            call_limit=goal["call_limit"],
            limit=limit,
        )
    ):
        return
    with store.exclusive(), store.db:
        # Calls may have been charged, or the plan ended, during the question.
        if not store.db.execute(
            """UPDATE goals SET call_limit=? WHERE id=? AND project=? AND state=?
               AND calls_used<=?""",
            (limit, number, store.key, goal["state"], limit),
        ).rowcount:
            raise ValueError("Plan changed or already used more calls. Review /goal.")


def _retryable(store, number, pos):
    """Return the ended task of a step that left nothing behind to apply twice."""
    from continuum_code.core import tasks

    goal, _, states = inspect_steps(store, number)
    if goal["state"] != "active":
        raise ValueError(f"Plan is not active. Review /goal show {number}.")
    if states.get(pos) not in ("cancelled", "reverted"):
        raise ValueError("Only a discarded, cancelled or rolled back step can retry.")
    task = store.db.execute(
        "SELECT task FROM goal_steps WHERE goal=? AND position=?", (number, pos)
    ).fetchone()[0]
    if store.db.execute(
        """SELECT 1 FROM changes c JOIN batches b ON b.change_id=c.id
           WHERE c.project=? AND b.batch=? AND c.state IN ('applied','writing')""",
        (store.key, f"task:{task}"),
    ).fetchone():
        raise ValueError(f"Its files are still changed. Use /rollback {task} first.")
    # A saved proposal would lose its plan limits once the step is unlinked.
    for chat in store.db.execute(
        "SELECT id,history FROM chats WHERE project=? AND pending!='{}'", (store.key,)
    ):
        if tasks.proposal_id(json.loads(chat["history"])) == task:
            raise ValueError(
                f"Its proposal is still saved. Use /resume {chat['id']}, then /discard."
            )
    return task


def retry(store, number, pos):
    with store.exclusive(), store.db:
        task = _retryable(store, number, pos)
        store.db.execute(
            """UPDATE goal_steps SET task=NULL,checked=NULL
               WHERE goal=? AND position=? AND task=?""",
            (number, pos, task),
        )
        store.db.execute(
            "UPDATE goal_context SET evidence=NULL WHERE goal=? AND position=?",
            (number, pos),
        )


def _items(value):
    return tuple(item.strip() for item in value.split(",")) if value.strip() else ()


def _numbers(value):
    items = _items(value)
    if any(not d.isascii() or not d.isdigit() or len(d) > 1 for d in items):
        raise ValueError(f"Enter step numbers from 1 to {MAX_STEPS}.")
    return tuple(map(int, items))


def command(store, arg, ask, yes, session=None):
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not arg or (arg.isascii() and arg.isdigit() and len(arg) <= 9 and int(arg)):
        page = int(arg or 1)
        asks = getattr(session, "interactive", False)
        print(t("  Plans") if asks else t("  Plans · {usage}", usage=said(USAGE)))
        rows = store.db.execute(
            """SELECT id,state,goal FROM goals WHERE project=?
                ORDER BY id DESC LIMIT 20 OFFSET ?""",
            (store.key, (page - 1) * 20),
        ).fetchall()
        for row in rows:
            print(f"  {row['id']} · {said(row['state'])} ·", clean(redact(row["goal"])))
        if not rows:
            print(t("  No goals on this page."))
        return
    if action == "link":
        parts = value.split()
        if len(parts) != 3 or not all(map(_id, parts)):
            raise ValueError("Use /goal link ID STEP DECISION.")
        number, pos, decision = map(int, parts)
        print(show(store, number))
        if yes(
            t(
                "Link step {pos} to decision {decision}, replacing any previous link?",
                pos=pos,
                decision=decision,
            )
        ):
            with store.exclusive(), store.db:
                goal, _, states = inspect_steps(store, number)
                saved = _previous(store, number).get(pos)
                ids, conflicts = _context(store, number).get(pos, ([], []))
                if (
                    goal["state"] == "cancelled"
                    or states.get(pos) != "done"
                    or not saved
                    or conflicts
                    or decision not in ids
                    or decision not in json.loads(saved["decisions"])
                ):
                    raise ValueError(
                        "Choose a verified step and a matching current decision."
                    )
                store.db.execute(
                    "UPDATE goal_context SET evidence=? WHERE goal=? AND position=?",
                    (decision, number, pos),
                )
            print(t("  Evidence linked."))
        return
    if action == "template":
        from continuum_code.agents import goal_templates

        goal_templates.command(store, value, yes)
        return
    if action == "edit" and _id(value):
        edit(store, int(value), ask, yes)
        print(show(store, int(value)))
        return
    if action == "budget":
        goal_id, _, limit = value.partition(" ")
        if not _id(goal_id) or not _id(limit) or not 1 <= int(limit) <= MAX_CALLS:
            raise ValueError(f"Use /goal budget ID CALLS (1–{MAX_CALLS}).")
        budget(store, int(goal_id), int(limit), yes)
        print(show(store, int(goal_id)))
        return
    if action == "retry":
        parts = value.split()
        if len(parts) != 2 or not all(map(_id, parts)):
            raise ValueError("Use /goal retry ID STEP.")
        number, pos = map(int, parts)
        if session and session.pending():
            raise ValueError("Resolve pending edits first.")
        _retryable(store, number, pos)
        print(show(store, number))
        if yes(
            t(
                "Prepare step {pos} to run again? Its earlier task stays in /tasks.",
                pos=pos,
            )
        ):
            retry(store, number, pos)
            print(t("  Step {pos} reset · /goal next {number}", pos=pos, number=number))
        return
    if action in ("next", "verify") and _id(value) and session:
        number = int(value)
        if action == "next":
            advance(session, number, yes)
        else:
            verify(session, number)
        print(show(store, number))
        return
    if action == "auto" and session:
        from continuum_code.agents import goal_auto

        goal_auto.command(session, value, yes)
        return
    if action == "draft" and session:
        draft(session, _text(value), yes)
        return
    if action == "new":
        _text(value)
        steps = []
        for i in range(1, MAX_STEPS + 1):
            text = ask(t("Step {i} [Enter to finish] › ", i=i)).strip()
            if not text:
                break
            _text(text)
            paths = _items(ask(t("Files [optional, comma-separated] › ")))
            deps = _numbers(
                ask(t("Depends on [optional, step numbers separated by commas] › "))
            )
            steps.append(Step(text, paths, deps))
        if not steps:
            print(t("  No goal saved."))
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
        raise ValueError("Use " + USAGE)
    print(show(store, number))
    if action in ("new", "accept"):
        if yes(t("Accept this plan without executing steps or granting permissions?")):
            accept(store, number)
            print(t("  Goal {number} active. No steps executed.", number=number))
        elif action == "new":
            print(t("  Saved as draft · /goal accept {number}", number=number))
    elif action == "cancel" and yes(t("Cancel this plan and keep its history?")):
        cancel(store, number)
        print(t("  Goal {number} cancelled.", number=number))


def _id(value):
    return value.isascii() and value.isdigit() and len(value) <= 18 and int(value) > 0


def draft(session, title, yes):
    from continuum_code.models import providers

    model = session.model
    if model.provider not in providers.LOCAL:
        raise ValueError("Select a local model before drafting a plan.")
    if not yes(
        t(
            "Send only the objective to {model} for one local planning call?",
            model=clean(model),
        )
    ):
        return
    response = providers.ask(
        model,
        [
            {
                "role": "system",
                "content": "Return a steps array of 1-8 small editing steps, each with text, paths (array of relative file names), deps (array of prerequisite step numbers, starting at 1). No markdown or file contents.",
            },
            {"role": "user", "content": title},
        ],
        draft_plan=True,
        output_limit=1200,
    )
    try:
        raw = response["steps"]
        if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_STEPS:
            raise ValueError
        steps = []
        for item in raw:
            if (
                not isinstance(item, dict)
                or set(item) != {"text", "paths", "deps"}
                or not all(isinstance(item[k], list) for k in ("paths", "deps"))
            ):
                raise ValueError
            if len(item["paths"]) > 8:
                raise ValueError
            steps.append(Step(item["text"], tuple(item["paths"]), tuple(item["deps"])))
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ValueError("Invalid plan response. No steps saved.") from None
    number = create(session.store, title, steps)
    print(show(session.store, number))
    print(t("  Saved as draft · /goal accept {number}", number=number))


def linked(store, task):
    if not task:
        return None
    return store.db.execute(
        """SELECT s.*,g.state,g.calls_used,g.call_limit FROM goal_steps s
        JOIN goals g ON g.id=s.goal WHERE g.project=? AND s.task=?""",
        (store.key, task),
    ).fetchone()


def guard(store, task, names=()):
    row = linked(store, task)
    if not row:
        return
    if row["state"] != "active":
        raise ValueError("Plan is no longer active. Review /goal.")
    saved = _previous(store, row["goal"]).get(row["position"])
    ids, conflicts = _context(store, row["goal"])[row["position"]]
    if conflicts or (saved and json.loads(saved["decisions"]) != ids):
        raise ValueError("Project decisions changed. Review /goal and /memory project.")
    paths = json.loads(row["paths"])
    if paths and set(names) - set(paths):
        raise ValueError("Outside the planned files. No changes permitted.")


def charge(store, number, count):
    # The provider reserves every inference, including reads, repairs and vision.
    with store.db:
        if not store.db.execute(
            """UPDATE goals SET calls_used=calls_used+?
                WHERE id=? AND project=? AND state='active' AND calls_used+?<=call_limit""",
            (count, number, store.key, count),
        ).rowcount:
            raise ValueError("Plan inactive or call budget exhausted. Review /goal.")


@contextmanager
def metered(store, task):
    from continuum_code.core import task_resources

    row = linked(store, task)
    if not row:
        yield
        return
    guard(store, task)
    token = task_resources.plan_charge.set(
        lambda count: charge(store, row["goal"], count)
    )
    try:
        yield
    finally:
        task_resources.plan_charge.reset(token)


def bind(store, task, link, paid=False):
    # Caller already holds SQLite's writer transaction for the new task.
    number, pos = link
    goal, _, states = inspect_steps(store, number)
    if (
        goal["state"] != "active"
        or (not paid and goal["calls_used"] >= goal["call_limit"])
        or states.get(pos) != "ready"
        or set(states.values()) - {"done", "ready", "blocked"}
    ):
        raise ValueError("Plan changed or not ready. Review /goal.")
    if not store.db.execute(
        "UPDATE goal_steps SET task=? WHERE goal=? AND position=? AND task IS NULL",
        (task, number, pos),
    ).rowcount:
        raise ValueError("Step already started.")


def step_prompt(step):
    if step.paths:
        return step.text + "\nEdit only: " + ", ".join(step.paths)
    return step.text


def ready(session, number):
    """Check the plan, the model and the workspace before any inference."""
    from continuum_code.models.providers import LOCAL

    store = session.store
    project_memory.records(store)
    goal, steps, states = inspect_steps(store, number)
    if goal["state"] != "active":
        raise ValueError(f"Plan is not active. Review /goal show {number}.")
    if reason := obstacle(goal, states):
        raise ValueError(reason)
    if (
        session.mode == "plan"
        or session.pending()
        or session.model.provider not in LOCAL
    ):
        raise ValueError(
            "Use a local model, leave plan mode and resolve pending edits first."
        )
    if "conflict" in states.values():
        raise ValueError("Resolve conflicting project decisions before advancing.")
    if (
        set(states.values()) - {"done", "ready", "blocked"}
        or "ready" not in states.values()
    ):
        raise ValueError(
            f"Review /goal show {number}, /tasks or /goal verify {number} before advancing."
        )
    rules = Exclusions(store.root)
    if any(
        rules.blocked(name)
        for pos, step in enumerate(steps, 1)
        if states[pos] != "done"
        for name in step.paths
    ):
        raise ValueError("A planned path is now excluded.")
    return goal, steps, states


def advance(session, number, yes):
    from continuum_code.core import tasks

    store = session.store
    _, steps, states = ready(session, number)
    pos = next(i for i, state in states.items() if state == "ready")
    step = steps[pos - 1]
    if project_memory.lookup(store, step.text)[1]:
        raise ValueError("Review conflicting project decisions before advancing.")
    print(show(store, number))
    if not yes(
        t(
            "Run only step {pos} in isolated mode with local model {model}?",
            pos=pos,
            model=clean(session.model),
        )
    ):
        return
    prompt = step_prompt(step)
    session.mode = "isolated"
    with tasks.execute(session, prompt, False, goal_step=(number, pos)) as task:
        print(
            t(
                "  Goal {number} · step {pos} · task {task}",
                number=number,
                pos=pos,
                task=task,
            )
        )
        session.run(prompt)


def checked(store, number, digest):
    from continuum_code.agents.team import fingerprint

    with store.exclusive(), store.db:
        if (
            _find(store, number)["state"] != "active"
            or fingerprint(snapshot(store.root)) != digest
        ):
            raise ValueError("Plan or project changed. Verification not recorded.")
        store.db.execute(
            """UPDATE goal_steps SET checked=? WHERE goal=? AND task IN
            (SELECT id FROM tasks WHERE project=? AND state='completed' AND step='applied')""",
            (digest, number, store.key),
        )


def finish(store, task):
    row = linked(store, task)
    if row and row["state"] == "active":
        number = row["goal"]
        with store.exclusive(), store.db:
            if set(inspect_steps(store, number)[2].values()) == {"done"}:
                store.db.execute(
                    "UPDATE goals SET state='done' WHERE id=? AND state='active'",
                    (number,),
                )


def verify(session, number):
    from continuum_code.agents.team import fingerprint
    from continuum_code.execution.web_check import page_for

    store = session.store
    goal, _, states = inspect_steps(store, number)
    if set(states.values()) & {"cancelled", "reverted", "stale"} and (
        reason := obstacle(goal, states)
    ):
        raise ValueError(reason)
    if (
        goal["state"] != "active"
        or session.pending()
        or "needs check" not in states.values()
        or set(states.values()) - {"ready", "blocked", "needs check", "done"}
    ):
        raise ValueError(
            "Verify applied steps only. Resolve pending or stale edits first."
        )
    session.reset()
    digest = fingerprint(session.files)
    page = page_for(session.files, session.files)
    if not session.authorize(page, runs=1):
        print(t("  Verification pending. No check recorded."))
        return
    try:
        task = store.db.execute(
            "SELECT max(task) FROM goal_steps WHERE goal=?", (number,)
        ).fetchone()[0]
        with metered(store, task):
            passed = session.check()[0]
        if passed:
            checked(store, number, digest)
            finish(store, task)
    finally:
        session.verified = None
