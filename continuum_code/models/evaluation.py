"""Measure a local model with fixed coding tasks through the usual edit path.

Tasks live in memory and run in the restricted test copy. The open project, its
decisions and its chats are never read or sent.
"""

import io
import json
import math
import re
import time
from collections import Counter
from contextlib import redirect_stdout

from continuum_code.core import task_resources, telemetry, usage
from continuum_code.models.eval_tasks import SUITE, TASKS
from continuum_code.terminal.language import said, t
from continuum_code.workspace.edits import (
    Attempts,
    EditError,
    changes,
    failure_note,
    retry_note,
)
from continuum_code.workspace.workspace import clean, redact

USAGE = (
    "Use /eval, /eval run [MODEL] [--repeat N], /eval show [ID], "
    "/eval compare ID ID or /eval case."
)
MAX_RUNS = 5
KEEP = 20
MINUTES = 20
REASONS = {
    "nothing": "no changes proposed",
    "edit": "edit did not apply",
    "check": "wrong result",
    "reply": "unreadable reply",
    "length": "reply too long",
    "read": "repeated reads",
    "context": "not enough context",
    "time": "too slow",
}
_CONTEXT = re.compile(r"Not enough context|exceeds available space")
_BUDGET = "Inference time budget reached"


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS evaluations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL,
        version TEXT NOT NULL, suite TEXT NOT NULL, provider TEXT NOT NULL,
        model TEXT NOT NULL, seconds REAL NOT NULL, calls INTEGER NOT NULL,
        tokens INTEGER, settings TEXT NOT NULL, results TEXT NOT NULL)""")


def _attempt(model, tree, task, error, tried):
    """Return a changed tree, the kind of failure and feedback for another try.

    Without feedback the task ends, as the same reply would end a chat request.
    """
    from continuum_code.models.providers import ModelError, propose

    try:
        reply = propose(model, tree, [], task.prompt, error)
    except ModelError as exc:
        return None, exc.kind, ""
    except ValueError as exc:
        # Anything else comes from the server and must not count as a mistake.
        if _CONTEXT.search(str(exc)):
            return None, "context", ""
        raise
    if not reply["edits"]:
        return None, "nothing", ""
    try:
        return changes(tree, reply["edits"]), "", ""
    except EditError as exc:
        note = tried.STALLED if tried.repeated(tree, reply["edits"]) else ""
        return None, "edit", note + retry_note(str(exc))
    except ValueError:
        return None, "edit", ""


def solve(model, task, attempts, *, trace=None):
    """Run one task with the same retries as a chat request."""
    from continuum_code.execution.runner import test

    tree, error, kind, tried = dict(task.files), "", "", Attempts()
    check = task.overlay()
    if trace is None:
        trace = []
    for attempt in range(1, attempts + 1):
        changed, kind, error = _attempt(model, tree, task, error, tried)
        if changed is None:
            trace.append(kind)
            if not error:
                return [kind, attempt]
            continue
        tree = changed
        # The check wins over any file of that name written by the model.
        passed, log = test({**tree, **check})
        trace.append("pass" if passed else "check")
        if passed:
            return ["pass", attempt]
        note = tried.STALLED if tried.repeated(tree) else ""
        kind, error = "check", note + failure_note(redact(clean(log)))
    return [kind, attempts]


def run(session, model, tasks=TASKS):
    from continuum_code.memory.context_window import Budget

    options = session.preferences.options
    attempts = options["attempts"]
    meter = task_resources.Meter(
        len(tasks) * attempts * 4,
        options["output_cap"],
        MINUTES * 60,
        options["client_mb"],
        started=time.monotonic(),
    )
    token = task_resources.current.set(meter)
    results, traces = {}, {}
    try:
        # Keep these requests out of the current chat's token totals.
        with usage.capture() as entries:
            for number, task in enumerate(tasks, 1):
                started = time.monotonic()
                try:
                    with redirect_stdout(io.StringIO()):
                        trace = []
                        state, used = solve(model, task, attempts, trace=trace)
                        if len(trace) > 1:
                            traces[task.name] = trace
                except ValueError as exc:
                    if _BUDGET not in str(exc):
                        raise
                    for late in tasks[number - 1 :]:
                        results[late.name] = ["time", 0]
                    print(
                        t(
                            "  × {minutes} minutes reached. The rest counts as too slow.",
                            minutes=MINUTES,
                        )
                    )
                    break
                results[task.name] = [state, used]
                print(
                    f"  {number:>2}/{len(tasks)} {'✓' if state == 'pass' else '×'} "
                    f"{task.name} · {time.monotonic() - started:.1f} s"
                    + ("" if state == "pass" else " · " + said(REASONS[state]))
                    + (
                        t(" · try {used}", used=used)
                        if state == "pass" and used > 1
                        else ""
                    ),
                    flush=True,
                )
    finally:
        task_resources.current.reset(token)
    counts = [sum(e[:2]) for e in entries if None not in e[:2]]
    tokens = sum(counts) if len(counts) == len(entries) else None
    settings = {"window": Budget.for_model(model).window, "attempts": attempts}
    # Older readers still see [final outcome, try count] for every task.
    # Only fixed labels are saved here, never generated code or test logs.
    if traces:
        settings["attempt_history"] = traces
    return results, time.monotonic() - meter.started, len(entries), tokens, settings


def save(store, model, results, seconds, calls, tokens, settings):
    return _save_runs(
        store, model, [(time.time(), (results, seconds, calls, tokens, settings))]
    )[0]


def _save_runs(store, model, runs):
    """Only hold a write transaction after all measurements have finished."""
    from continuum_code.terminal.terminal_ui import VERSION

    ids = []
    with store.db:
        for created, (results, seconds, calls, tokens, settings) in runs:
            number = store.db.execute(
                """INSERT INTO evaluations
                   (created,version,suite,provider,model,seconds,calls,tokens,settings,results)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    created,
                    VERSION,
                    SUITE,
                    model.provider,
                    model.name,
                    seconds,
                    calls,
                    tokens,
                    json.dumps(settings, sort_keys=True),
                    json.dumps(results),
                ),
            ).lastrowid
            ids.append(number)
        store.db.execute(
            """DELETE FROM evaluations WHERE provider=? AND model=? AND id NOT IN(
               SELECT id FROM evaluations WHERE provider=? AND model=?
               ORDER BY id DESC LIMIT ?)""",
            (model.provider, model.name, model.provider, model.name, KEEP),
        )
    return ids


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
        t(
            "  #{id} → #{id2} · {before} → {after} of {after2} · {seconds:.0f} s → {seconds2:.0f} s",
            id=old["id"],
            id2=new["id"],
            before=passed(before),
            after=passed(after),
            after2=len(after),
            seconds=old["seconds"],
            seconds2=new["seconds"],
        )
    )
    if old["version"] != new["version"]:
        yield t(
            "  PatchDawn {version} → {version2}",
            version=old["version"],
            version2=new["version"],
        )
    if old["settings"] != new["settings"]:
        a, b = (json.loads(row["settings"]) for row in (old, new))
        if any(a.get(key) != b.get(key) for key in ("window", "attempts")):
            yield t(
                "  Context or attempts differ. The comparison is not like for like."
            )
    if old["suite"] == SUITE:
        for kind in sorted({task.kind for task in TASKS}):
            names = [
                t.name
                for t in TASKS
                if t.kind == kind and t.name in before and t.name in after
            ]
            if not names:
                continue
            previous, current = (
                sum(run[n][0] == "pass" for n in names) for run in (before, after)
            )
            warning = " · regression" if current < previous else ""
            if previous and not current:
                warning += t(" · no tasks passed")
            yield t(
                "  {kind} · {previous} → {current} of {names}{warning}",
                kind=kind,
                previous=previous,
                current=current,
                names=len(names),
                warning=warning,
            )
    if won:
        yield t("  Now passes · ") + ", ".join(won)
    if lost:
        yield t("  No longer passes · ") + ", ".join(lost)
    if not won and not lost:
        yield t("  Same tasks passed.")
    elif chance(len(won), len(lost)) >= 0.05:
        yield t("  This difference can be chance. Repeat both runs before deciding.")
    else:
        yield t("  This difference is unlikely to be chance.")


def describe(store, row):
    results = json.loads(row["results"])
    good = [attempts for state, attempts in results.values() if state == "pass"]
    yield (
        t(
            "  #{id} · {value} · {provider} · PatchDawn {version}",
            id=row["id"],
            value=clean(redact(row["model"])),
            provider=row["provider"],
            version=row["version"],
        )
    )
    yield (
        t(
            "  {good}/{results} passed · {value} on the first try · {seconds:.0f} s · {calls} calls",
            good=len(good),
            results=len(results),
            value=good.count(1),
            seconds=row["seconds"],
            calls=row["calls"],
        )
        + (
            t(" · {tokens} tokens", tokens=row["tokens"])
            if row["tokens"] is not None
            else ""
        )
    )
    settings = json.loads(row["settings"])
    yield (
        t(
            "  Context {window} · up to {attempts} tries. A retry sees the failed check, so the first try is the stricter score.",
            window=settings["window"],
            attempts=settings["attempts"],
        )
    )
    if row["suite"] != SUITE:
        yield t("  Older task set. Run /eval run for comparable results.")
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
        yield f"  × {said(REASONS[state])} · " + ", ".join(names)
    for name, trace in settings.get("attempt_history", {}).items():
        labels = (
            said("passed" if state == "pass" else REASONS[state]) for state in trace
        )
        yield f"  {name} · " + " → ".join(labels)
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
            parts.append(
                t(
                    "{good}/{total} in {seconds:.0f} s",
                    good=passed(results),
                    total=len(results),
                    seconds=row["seconds"],
                )
            )
        needed = size_mb(name)
        if needed and memory:
            fit = (
                "fits"
                if needed <= memory * 0.7
                else "tight"
                if needed <= memory * 0.85
                else t("probably too large")
            )
            parts.append(
                t(
                    "about {value:.1f} GB at 4-bit, {fit}",
                    value=needed / 1024,
                    fit=t(fit),
                )
            )
        if name == best and len(measured) > 1:
            parts.append(t("best measured"))
        result[name] = " · ".join(parts)
    return result


def advice(store):
    """One closing line for /setup."""
    if not latest(store):
        return t("No measurements yet · /eval run tests the selected model")
    return t("Results come from /eval on this Mac · 30 short Python tasks")


def _run_options(value):
    # Preserve model names with spaces. Only a trailing --repeat N is valid.
    option = re.search(r"(?<!\S)--", value)
    if not option:
        return value, 1
    match = re.fullmatch(r"--repeat\s+([1-9][0-9]?)", value[option.start() :])
    if match and int(match[1]) <= MAX_RUNS:
        return value[: option.start()].rstrip(), int(match[1])
    raise ValueError(f"Use /eval run [MODEL] --repeat N with N from 1 to {MAX_RUNS}.")


def _summary(ids, runs):
    results = [measured[0] for _, measured in runs]
    scores = list(map(passed, results))
    total, count = len(results[0]), len(results)
    wins = {task: sum(r[task][0] == "pass" for r in results) for task in results[0]}
    variable = [f"{name} ({n}/{count})" for name, n in wins.items() if 0 < n < count]
    failed = [name for name, n in wins.items() if not n]
    yield "  " + " · ".join(
        f"#{i} {score}/{total}" for i, score in zip(ids, scores, strict=True)
    )
    yield (
        t(
            "  {scores}/{value} passed · range {scores2}–{scores3} of {total} · {value2:.0f} s",
            scores=sum(scores),
            value=total * count,
            scores2=min(scores),
            scores3=max(scores),
            total=total,
            value2=sum(measured[1] for _, measured in runs),
        )
    )
    yield t("  Always passed ({value})", value=sum(n == count for n in wins.values()))
    for label, names in ((t("Unstable"), variable), (t("Always failed"), failed)):
        yield f"  {label} ({len(names)})" + (" · " + ", ".join(names) if names else "")
    failures = Counter(
        state for row in results for state, _ in row.values() if state != "pass"
    )
    if failures:
        yield t("  Failures · ") + " · ".join(
            f"{n} {said(REASONS[state])}" for state, n in failures.most_common()
        )
    yield t("  These results describe this batch only. Use /eval show ID for details.")


def command(session, arg, yes):
    from continuum_code.models.providers import LOCAL, Model, models

    store = session.store
    action, _, value = arg.partition(" ")
    value = value.strip()
    if action == "case":
        from continuum_code.models import eval_cases

        return eval_cases.command(session, value, yes)
    if not action:
        rows = latest(store)
        for row in rows:
            results = json.loads(row["results"])
            print(
                f"  #{row['id']} {clean(redact(row['model']))} · "
                + t(
                    "{good}/{total} in {seconds:.0f} s",
                    good=passed(results),
                    total=len(results),
                    seconds=row["seconds"],
                )
            )
        asks = getattr(session, "interactive", False)
        if not rows or not asks:
            none = "" if rows else t("No measurements yet. ")
            print("  " + none + ("" if asks else said(USAGE)))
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
    value, count = _run_options(value)
    model = session.model
    if model.provider not in LOCAL:
        raise ValueError("Evaluation requires a local model. Use /setup.")
    if value:
        model = Model(model.provider, value)
    if model.name not in models(model.provider):
        raise ValueError("That model is not available on the local server.")
    print(
        t(
            "  {tasks} short Python tasks · fictional files · up to {minutes} min per run\n  Your project and chats are not used. The server may load the model.",
            tasks=len(TASKS),
            minutes=MINUTES,
        )
    )
    scope = (
        ""
        if count == 1
        else t(
            " · {count} runs, up to {value} min total",
            count=count,
            value=count * MINUTES,
        )
    )
    if not yes(
        t("Measure {name} on this Mac{scope}?", name=clean(model.name), scope=scope)
    ):
        return
    runs = []
    try:
        for index in range(1, count + 1):
            if count > 1:
                print(t("  Run {index}/{count}", index=index, count=count), flush=True)
            measured = run(session, model)
            runs.append((time.time(), measured))
        ids = _save_runs(store, model, runs)
    except (KeyboardInterrupt, ValueError, OSError, RuntimeError):
        print(t("  Measurement stopped. No result saved."))
        raise
    if count == 1:
        print("\n".join(describe(store, find(store, ids[0]))))
    else:
        print("\n".join(_summary(ids, runs)))
