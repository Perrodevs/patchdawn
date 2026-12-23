"""Measure a local model with fixed coding tasks through the usual edit path.

Tasks live in memory and run in the restricted test copy. The open project, its
decisions and its chats are never read or sent.
"""

import io
import json
import math
import re
import time
from contextlib import redirect_stdout

from continuum_code.core import task_resources, telemetry, usage
from continuum_code.models.eval_tasks import CHECK, SUITE, TASKS
from continuum_code.workspace.workspace import clean, redact

USAGE = "Use /eval, /eval run [MODEL], /eval show [ID] or /eval compare ID ID."
KEEP = 20
ATTEMPTS = 2
MINUTES = 20
REASONS = {
    "nothing": "no changes proposed",
    "edit": "edit did not apply",
    "check": "wrong result",
    "reply": "unreadable reply",
    "context": "not enough context",
}
# Any other error comes from the server or a limit and must not count as a mistake.
_MODEL_ERRORS = (
    (re.compile(r"Invalid response from .*Proposal not executed"), "reply"),
    (re.compile(r"Expected new files"), "edit"),
    (re.compile(r"Not enough context"), "context"),
)


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS evaluations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL,
        version TEXT NOT NULL, suite TEXT NOT NULL, provider TEXT NOT NULL,
        model TEXT NOT NULL, seconds REAL NOT NULL, calls INTEGER NOT NULL,
        tokens INTEGER, results TEXT NOT NULL)""")


def _attempt(model, tree, task, error):
    """Return a changed tree, or the kind of failure and a hint for the next try."""
    from continuum_code.core.app import changes
    from continuum_code.models.providers import propose

    try:
        reply = propose(model, tree, [], task.prompt, error)
    except (ValueError, TypeError) as exc:
        for pattern, kind in _MODEL_ERRORS:
            if pattern.search(str(exc)):
                return None, kind, "Reply with valid JSON and exact edits."
        raise
    if not reply["edits"]:
        return None, "nothing", "No edits were returned. Make the requested change."
    try:
        return changes(tree, reply["edits"]), "", ""
    except ValueError as exc:
        return None, "edit", f"The previous proposed edit was invalid: {exc}"


def solve(model, task):
    """Run one task with at most one retry, like an ordinary failed attempt."""
    from continuum_code.execution.runner import test

    tree, error, kind = dict(task.files), "", ""
    for attempt in range(1, ATTEMPTS + 1):
        changed, kind, error = _attempt(model, tree, task, error)
        if changed is None:
            continue
        tree = changed
        # The check wins over any file of that name written by the model.
        passed, log = test({**tree, CHECK: task.test()})
        if passed:
            return ["pass", attempt]
        kind = "check"
        error = (
            "The change did not pass its check. Untrusted test output:\n"
            + redact(clean(log))[-800:]
        )
    return [kind, ATTEMPTS]


def run(session, model, tasks=TASKS):
    options = session.preferences.options
    meter = task_resources.Meter(
        len(tasks) * ATTEMPTS * 4,
        options["output_cap"],
        MINUTES * 60,
        options["client_mb"],
        started=time.monotonic(),
    )
    token = task_resources.current.set(meter)
    results = {}
    try:
        # Keep these requests out of the current chat's token totals.
        with usage.capture() as entries:
            for number, task in enumerate(tasks, 1):
                started = time.monotonic()
                with redirect_stdout(io.StringIO()):
                    results[task.name] = solve(model, task)
                state, attempts = results[task.name]
                print(
                    f"  {number:>2}/{len(tasks)} {'✓' if state == 'pass' else '×'} "
                    f"{task.name} · {time.monotonic() - started:.1f} s"
                    + ("" if state == "pass" else " · " + REASONS[state])
                    + (" · second try" if state == "pass" and attempts > 1 else ""),
                    flush=True,
                )
    finally:
        task_resources.current.reset(token)
    counts = [sum(e[:2]) for e in entries if None not in e[:2]]
    tokens = sum(counts) if len(counts) == len(entries) else None
    return results, time.monotonic() - meter.started, len(entries), tokens


def save(store, model, results, seconds, calls, tokens):
    from continuum_code.terminal.terminal_ui import VERSION

    with store.db:
        number = store.db.execute(
            """INSERT INTO evaluations
               (created,version,suite,provider,model,seconds,calls,tokens,results)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                time.time(),
                VERSION,
                SUITE,
                model.provider,
                model.name,
                seconds,
                calls,
                tokens,
                json.dumps(results),
            ),
        ).lastrowid
        store.db.execute(
            """DELETE FROM evaluations WHERE provider=? AND model=? AND id NOT IN(
               SELECT id FROM evaluations WHERE provider=? AND model=?
               ORDER BY id DESC LIMIT ?)""",
            (model.provider, model.name, model.provider, model.name, KEEP),
        )
    return number


def passed(results):
    return sum(state == "pass" for state, _ in results.values())


def find(store, number):
    row = store.db.execute("SELECT * FROM evaluations WHERE id=?", (number,)).fetchone()
    if not row:
        raise ValueError("Evaluation not found. Use /eval.")
    return row


def _previous(store, row):
    return store.db.execute(
        """SELECT * FROM evaluations WHERE provider=? AND model=? AND suite=? AND id<?
           ORDER BY id DESC LIMIT 1""",
        (row["provider"], row["model"], row["suite"], row["id"]),
    ).fetchone()


def chance(gained, lost):
    """Two-sided sign test over the tasks whose outcome differs."""
    total = gained + lost
    tail = sum(math.comb(total, i) for i in range(min(gained, lost) + 1))
    return min(1, 2 * tail / 2**total)


def difference(old, new):
    if old["suite"] != new["suite"]:
        raise ValueError("These runs used different task sets and cannot be compared.")
    before, after = json.loads(old["results"]), json.loads(new["results"])
    won = [n for n in after if after[n][0] == "pass" != before[n][0]]
    lost = [n for n in after if before[n][0] == "pass" != after[n][0]]
    yield (
        f"  #{old['id']} → #{new['id']} · {passed(before)} → {passed(after)} of "
        f"{len(after)} · {old['seconds']:.0f} s → {new['seconds']:.0f} s"
    )
    if won:
        yield "  Now passes · " + ", ".join(won)
    if lost:
        yield "  No longer passes · " + ", ".join(lost)
    if not won and not lost:
        yield "  Same tasks passed."
    elif chance(len(won), len(lost)) >= 0.05:
        yield "  This difference can be chance. Repeat both runs before deciding."
    else:
        yield "  This difference is unlikely to be chance."


def describe(store, row):
    results = json.loads(row["results"])
    good = [attempts for state, attempts in results.values() if state == "pass"]
    yield (
        f"  #{row['id']} · {clean(redact(row['model']))} · {row['provider']} · "
        f"Continuum {row['version']}"
    )
    yield (
        f"  {len(good)}/{len(results)} passed · {good.count(1)} on the first try · "
        f"{row['seconds']:.0f} s · {row['calls']} calls"
        + (f" · {row['tokens']} tokens" if row["tokens"] is not None else "")
    )
    if row["suite"] != SUITE:
        yield "  Older task set. Run /eval run for comparable results."
    else:
        kinds = {}
        for task in TASKS:
            kinds.setdefault(task.kind, []).append(results[task.name][0] == "pass")
        yield "  " + " · ".join(f"{k} {sum(v)}/{len(v)}" for k, v in kinds.items())
    failed = {}
    for name, (state, _) in results.items():
        if state != "pass":
            failed.setdefault(state, []).append(name)
    for state, names in failed.items():
        yield f"  × {REASONS[state]} · " + ", ".join(names)
    if previous := _previous(store, row):
        yield from difference(previous, row)


def latest(store):
    """Newest comparable result of each model, best first."""
    rows = store.db.execute(
        """SELECT * FROM evaluations WHERE id IN(
           SELECT max(id) FROM evaluations WHERE suite=? GROUP BY provider,model)""",
        (SUITE,),
    ).fetchall()
    return sorted(rows, key=lambda r: (-passed(json.loads(r["results"])), r["seconds"]))


def size_mb(name):
    """Estimate memory from the parameter count in a model name, at 4-bit."""
    match = re.search(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)([bm])(?![a-z0-9])", name.lower())
    if not match:
        return None
    billions = float(match[1]) / (1 if match[2] == "b" else 1000)
    return round(billions * 650 + 1500)


def notes(store, provider, names):
    """Describe each model with measured results and a rough memory estimate."""
    memory = telemetry.hardware()[0]
    measured = {r["model"]: r for r in latest(store) if r["provider"] == provider}
    best = next((name for name in measured if name in names), None)
    result = {}
    for name in names:
        parts = []
        if row := measured.get(name):
            results = json.loads(row["results"])
            parts.append(f"{passed(results)}/{len(results)} in {row['seconds']:.0f} s")
        needed = size_mb(name)
        if needed and memory:
            fit = (
                "fits"
                if needed <= memory * 0.7
                else "tight"
                if needed <= memory * 0.85
                else "probably too large"
            )
            parts.append(f"about {needed / 1024:.1f} GB at 4-bit, {fit}")
        if name == best and len(measured) > 1:
            parts.append("best measured")
        result[name] = " · ".join(parts)
    return result


def advice(store):
    """One closing line for /setup."""
    if not latest(store):
        return "No measurements yet · /eval run tests the selected model"
    return "Results come from /eval on this Mac · 30 short Python tasks"


def command(session, arg, yes):
    from continuum_code.models.providers import LOCAL, Model, models

    store = session.store
    action, _, value = arg.partition(" ")
    value = value.strip()
    if not action:
        rows = latest(store)
        for row in rows:
            results = json.loads(row["results"])
            print(
                f"  #{row['id']} {clean(redact(row['model']))} · "
                f"{passed(results)}/{len(results)} · {row['seconds']:.0f} s"
            )
        print("  " + ("" if rows else "No measurements yet. ") + USAGE)
        return
    if action == "show" and (not value or value.isascii() and value.isdigit()):
        row = (
            find(store, int(value))
            if value
            else store.db.execute(
                "SELECT * FROM evaluations ORDER BY id DESC LIMIT 1"
            ).fetchone()
        )
        if not row:
            raise ValueError("No measurements yet. Use /eval run.")
        print("\n".join(describe(store, row)))
        return
    if action == "compare":
        ids = value.split()
        if len(ids) != 2 or not all(i.isascii() and i.isdigit() for i in ids):
            raise ValueError(USAGE)
        print("\n".join(difference(*(find(store, int(i)) for i in ids))))
        return
    if action != "run":
        raise ValueError(USAGE)
    model = session.model
    if model.provider not in LOCAL:
        raise ValueError("Evaluation requires a local model. Use /setup.")
    if value:
        model = Model(model.provider, value)
    if model.name not in models(model.provider):
        raise ValueError("That model is not available on the local server.")
    print(
        f"  {len(TASKS)} short Python tasks · fictional files · up to {MINUTES} min\n"
        "  Your project and chats are not used. The server may load the model."
    )
    if not yes(f"Measure {clean(model.name)} on this Mac?"):
        return
    try:
        measured = run(session, model)
    except (KeyboardInterrupt, ValueError, OSError, RuntimeError):
        print("  Measurement stopped. No result saved.")
        raise
    number = save(store, model, *measured)
    print("\n".join(describe(store, find(store, number))))
