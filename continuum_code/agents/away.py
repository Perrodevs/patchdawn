"""Run a queue of plans while nobody is watching, and write nothing.

Each verified step is saved in the local database, never in the project. After a
shutdown the queue goes on from the last saved step. Approval comes at the end,
plan by plan, when the user is back.
"""

import fcntl
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from continuum_code.agents import goal_auto, goals
from continuum_code.core import desktop, task_resources
from continuum_code.memory import project_memory
from continuum_code.terminal.language import said, t
from continuum_code.workspace import project_rules
from continuum_code.workspace.workspace import clean, redact

USAGE = (
    "Use /away add PLAN, /away start [HOURS] [calls=N] [battery=N], /away review, "
    "/away remove PLAN or /away."
)
WAITING = ("queued", "running")
LABELS = {
    "queued": "waiting",
    "running": "interrupted, will go on",
    "finished": "finished · /away review",
    "stopped": "needs you",
}


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS diff_reviews(
        project TEXT PRIMARY KEY, agent TEXT NOT NULL, remaining INTEGER NOT NULL,
        token TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS away_plans(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, goal INTEGER NOT NULL,
        state TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
        plan TEXT NOT NULL DEFAULT '', base TEXT NOT NULL DEFAULT '',
        steps TEXT NOT NULL DEFAULT '[]', seconds REAL NOT NULL DEFAULT 0,
        UNIQUE(project,goal))""")


def rows(store):
    return store.db.execute(
        "SELECT * FROM away_plans WHERE project=? ORDER BY id", (store.key,)
    ).fetchall()


def _set(store, number, **fields):
    names = ",".join(name + "=?" for name in fields)
    with store.db as db:
        db.execute(
            f"UPDATE away_plans SET {names} WHERE project=? AND goal=?",
            (*fields.values(), store.key, number),
        )


@contextmanager
def _alone(store):
    from continuum_code.memory.storage import home

    name = hashlib.sha256(store.key.encode()).hexdigest()
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
    with os.fdopen(os.open(home() / f"away-{name}.lock", flags, 0o600), "r+b") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("The queue is running in another terminal.") from None
        yield


# Energy -----------------------------------------------------------------------


def battery():
    """Return the charge while on battery, or None on a charger or without one."""
    if not desktop.MAC:
        for folder in Path("/sys/class/power_supply").glob("BAT*"):
            try:
                if (folder / "status").read_text().strip() == "Discharging":
                    return int((folder / "capacity").read_text())
            except (OSError, ValueError):
                continue
        return None
    try:
        text = subprocess.run(
            ["/usr/bin/pmset", "-g", "batt"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r"\b(\d{1,3})%", text)
    return int(found[1]) if found and "'Battery Power'" in text else None


@contextmanager
def _awake():
    """Keep the Mac from sleeping by itself until this process ends."""
    helper = None
    if desktop.MAC:
        try:
            helper = subprocess.Popen(
                ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            helper = None
    try:
        yield
    finally:
        if helper:
            helper.terminate()
            helper.wait()


# Run --------------------------------------------------------------------------


def _plan(steps):
    data = [[s.text, list(s.paths), list(s.deps)] for s in steps]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def _charge(store, number, count):
    """Plans are still drafts here, so check their own limit directly."""
    with store.db as db:
        if not db.execute(
            """UPDATE goals SET calls_used=calls_used+? WHERE id=? AND project=?
               AND state IN ('draft','active') AND calls_used+?<=call_limit""",
            (count, number, store.key, count),
        ).rowcount:
            raise ValueError("The plan was changed or used all its model calls.")


def add(session, number):
    store = session.store
    goal, steps, states = goals.inspect_steps(store, number)
    if goal["state"] not in ("draft", "active"):
        raise ValueError("This plan has already ended.")
    if any(not s.paths for i, s in enumerate(steps, 1) if states[i] != "done"):
        raise ValueError("Every step needs its files. Set them with /goal edit.")
    if set(states.values()) - {"done", "ready", "blocked"}:
        raise ValueError(f"Review /goal show {number} first.")
    with store.exclusive(), store.db as db:
        db.execute(
            "INSERT OR IGNORE INTO away_plans(project,goal,state) VALUES(?,?,'queued')",
            (store.key, number),
        )
    print(t("  Added · {value} · /away start", value=clean(goal["goal"])[:80]))


def _limits(text):
    hours, calls, floor = 8.0, 200, 30
    for word in text.split():
        name, separator, value = word.partition("=")
        if not separator and re.fullmatch(r"\d{1,2}(\.\d)?", word):
            hours = float(word)
        elif name == "calls" and value.isdecimal() and len(value) < 5:
            calls = int(value)
        elif name == "battery" and value.isdecimal() and len(value) < 3:
            floor = int(value)
        else:
            raise ValueError(USAGE)
    if not 0.1 <= hours <= 14 or not 1 <= calls <= 2000 or not 5 <= floor <= 95:
        raise ValueError("Use 0.1 to 14 hours, 1 to 2000 calls and battery 5 to 95.")
    return hours, calls, floor


def _tree(tree, saved):
    for step in saved:
        tree = {**tree, **{name: new for name, (_, new) in step["items"].items()}}
    return {name: text for name, text in tree.items() if text is not None}


def _advance(session, row, tree, meter, floor):
    """Run the remaining steps of one plan. Return the tree after the last one."""
    from continuum_code.agents.team import fingerprint
    from continuum_code.execution import project_tests

    store, number = session.store, row["goal"]
    _, steps, states = goals.inspect_steps(store, number)
    base, plan = fingerprint(tree), _plan(steps)
    saved = json.loads(row["steps"])
    if saved and (row["base"] != base or row["plan"] != plan):
        # Its files or its text are different now, so earlier results prove nothing.
        saved = []
    _set(
        store,
        number,
        state="running",
        reason="",
        plan=plan,
        base=base,
        steps=json.dumps(saved),
    )
    tree = _tree(tree, saved)
    done = {step["position"] for step in saved}
    done |= {pos for pos, state in states.items() if state == "done"}
    started, before = time.monotonic(), row["seconds"]
    charge = task_resources.plan_charge.set(lambda count: _charge(store, number, count))
    try:
        for pos in goals._order(steps):
            if pos in done:
                continue
            level = battery()
            if level is not None and level <= floor:
                raise _Pause(f"Battery at {level}%.")
            step = steps[pos - 1]
            decisions, disputed = project_memory.lookup(store, step.text)
            if disputed:
                raise goal_auto.Stopped("A step conflicts with a project decision.")
            runners = project_tests.suites(session, tree)
            result = goal_auto._step(session, pos, step, tree, runners, decisions)
            tree = result.after
            saved.append(
                {
                    "position": pos,
                    "prompt": result.prompt,
                    "runners": list(result.runners),
                    "items": result.items(),
                }
            )
            # Saved before the next step starts, so a shutdown loses one at most.
            _set(
                store,
                number,
                steps=json.dumps(saved),
                seconds=before + time.monotonic() - started,
            )
    except (goal_auto.Stopped, ValueError, OSError, RuntimeError) as exc:
        if meter.used >= meter.calls:
            raise _Pause("All the model calls were used.") from exc
        if time.monotonic() - meter.started >= meter.seconds:
            raise _Pause("The time ended.") from exc
        reason = clean(redact(str(exc)))[:400]
        _set(store, number, state="stopped", reason=f"Step {pos} · {reason}")
        print(
            t(
                "  × Plan {number} stopped · {reason}",
                number=number,
                reason=said(reason),
            )
        )
        # The next plan starts without this one, which the user must look at.
        return None
    finally:
        task_resources.plan_charge.reset(charge)
    _set(store, number, state="finished")
    print(t("  ✓ Plan {number} finished in memory", number=number))
    return tree


class _Pause(Exception):
    """A limit of the whole queue. Everything saved so far stays."""


def start(session, text, yes):
    from continuum_code.execution import diagnostics, project_tests
    from continuum_code.models.providers import LOCAL

    hours, calls, floor = _limits(text)
    store = session.store
    queue = [row for row in rows(store) if row["state"] in WAITING]
    if not queue:
        raise ValueError("No plan is waiting. " + USAGE)
    if session.model.provider not in LOCAL or session.mode == "plan":
        raise ValueError("Use a local model and leave plan mode first.")
    if session.pending():
        raise ValueError("Use /apply or /discard first.")
    session.reset()
    session.report_masks()
    paths = set()
    for row in queue:
        goal, steps, states = goals.inspect_steps(store, row["goal"])
        if goal["state"] not in ("draft", "active"):
            raise ValueError(f"Plan {row['goal']} ended. /away remove {row['goal']}")
        left = goal["call_limit"] - goal["calls_used"]
        print(
            t(
                "  Plan {id} · {value} · {left} calls left",
                id=goal["id"],
                value=clean(goal["goal"])[:80],
                left=left,
            )
        )
        for pos, step in enumerate(steps, 1):
            if states[pos] != "done":
                paths |= set(step.paths)
                print(f"    {pos}. {clean(step.text)[:90]} · {', '.join(step.paths)}")
    # Both stop here when an approved command is out of date.
    if tests := project_tests.describe_suites(session, session.files):
        print(t("  Tests ·"), tests)
    if diagnostics.approved(store):
        diagnostics.current(session, session.files)
        print(t("  Checks ·"), diagnostics.names(store))
    if session.interactive:
        rules = project_rules.Rules(session.files, store, yes)
        rules.review(rules.applicable(paths))
    awake = t(" This Mac stays awake until it ends.") if desktop.MAC else ""
    if not yes(
        t(
            "Run {queue} plan(s) with local model {model} for up to {hours:g} h and {calls} calls, and pause at {floor}% battery? Your files stay unchanged until you review.{awake}",
            queue=len(queue),
            model=clean(session.model),
            hours=hours,
            calls=calls,
            floor=floor,
            awake=awake,
        )
    ):
        return
    options = session.preferences.options
    meter = task_resources.Meter(
        calls,
        options["output_cap"],
        round(hours * 3600),
        options["client_mb"],
        started=time.monotonic(),
    )
    limits = task_resources.current.set(meter)
    original = session.files
    tree, reason = original, ""
    try:
        with _awake():
            # A finished plan that still waits for review comes before the others.
            for row in rows(store):
                if row["state"] == "finished":
                    tree = _tree(tree, json.loads(row["steps"]))
                elif row["state"] in WAITING:
                    tree = _advance(session, row, tree, meter, floor) or tree
    except _Pause as exc:
        reason = str(exc) + " The rest waits for /away start."
    except KeyboardInterrupt:
        reason = "Stopped by you. Finished steps are saved. /away start goes on."
    finally:
        task_resources.current.reset(limits)
        meter.elapsed = time.monotonic() - meter.started
        session.last_meter = meter
    if reason:
        print("  ▲", said(reason))
    if session.scan_project() != original:
        print(t("  ▲ The project changed meanwhile. Affected plans will run again."))
    summary(session)


# Return -----------------------------------------------------------------------


def summary(session):
    store = session.store
    found = rows(store)
    if not found:
        asks = getattr(session, "interactive", False)
        print(t("  No plans in the queue.") + ("" if asks else " " + said(USAGE)))
        return
    print(t("  Away · nothing was applied"))
    for row in found:
        goal, steps, states = goals.inspect_steps(store, row["goal"])
        ready = len(json.loads(row["steps"]))
        left = sum(states[pos] != "done" for pos in range(1, len(steps) + 1))
        print(
            t(
                "  Plan {goal} · {value} · {value2} · {ready}/{left} steps · {calls_used} calls · {value3:.0f} min",
                goal=row["goal"],
                value=clean(goal["goal"])[:60],
                value2=said(LABELS[row["state"]]),
                ready=ready,
                left=left,
                calls_used=goal["calls_used"],
                value3=row["seconds"] / 60,
            )
        )
        if row["reason"]:
            print("    " + clean(said(row["reason"])))
    if any(json.loads(row["steps"]) for row in found):
        print(t("  /away review shows each change before anything is written"))


def review(session, yes):
    from continuum_code.agents.team import fingerprint
    from continuum_code.core.app import diff_lines
    from continuum_code.terminal import console_view as view

    store = session.store
    found = [row for row in rows(store) if json.loads(row["steps"])]
    if not found:
        raise ValueError("Nothing to review yet. See /away.")
    if session.pending() or session.mode == "plan":
        raise ValueError("Use /apply or /discard first, and leave plan mode.")
    for row in found:
        number, saved = row["goal"], json.loads(row["steps"])
        goal, steps, _ = goals.inspect_steps(store, number)
        session.reset()
        if row["base"] != fingerprint(session.files) or row["plan"] != _plan(steps):
            _set(store, number, state="queued", steps="[]", reason="")
            print(
                t(
                    "  Plan {number} was checked with other files. It has to run again. Use /away start",
                    number=number,
                )
            )
            continue
        lines, tree = [], session.files
        results = []
        for step in saved:
            before, tree = tree, _tree(tree, [step])
            results.append(
                goal_auto.Result(
                    step["position"], step["prompt"], before, tree, step["runners"]
                )
            )
            lines.append(
                t(
                    "Plan {number} · step {position}",
                    number=number,
                    position=step["position"],
                )
            )
            for name, (old, new) in sorted(step["items"].items()):
                lines += diff_lines(name, old, new)
        view.details(lines)
        done = ", ".join(str(step["position"]) for step in saved)
        if not yes(
            t(
                "Apply steps {done} of plan {number}, {value}? Their tests passed in a copy.",
                done=done,
                number=number,
                value=clean(goal["goal"])[:80],
            )
        ):
            print(
                t(
                    "  Kept for later. /away remove {number} deletes the result.",
                    number=number,
                )
            )
            break
        if goal["state"] == "draft":
            goals.accept(store, number)
        session.mode = "isolated"
        for result in results:
            goal_auto._apply(session, number, result)
        if goals._find(store, number)["state"] == "done":
            _remove(store, number)
            continue
        _set(store, number, steps="[]", base="")
        print(
            t(
                "  Plan {number} still has steps. Finish it with /goal show {number}.",
                number=number,
            )
        )
        break


def _remove(store, number):
    with store.db as db:
        return db.execute(
            "DELETE FROM away_plans WHERE project=? AND goal=?", (store.key, number)
        ).rowcount


def watch_row(store):
    return store.db.execute(
        "SELECT * FROM diff_reviews WHERE project=?", (store.key,)
    ).fetchone()


def show_watch(store):
    row = watch_row(store)
    print(t("  /away watch NAME CALLS · after /diff FILE · /away cancel"))
    if row:
        print(t("  Active · {agent} · {remaining} calls left",
                agent=clean(row["agent"]), remaining=row["remaining"]))


def watch(session, action, value, yes):
    from continuum_code.agents import subagents

    store = session.store
    row = watch_row(store)
    if action == "cancel" and not value:
        if row:
            with store.db as db:
                db.execute("DELETE FROM diff_reviews WHERE project=? AND token=?",
                           (store.key, row["token"]))
        return show_watch(store)
    name, _, count = value.partition(" ")
    if action != "watch" or not re.fullmatch(r"[1-9]|10", count):
        raise ValueError(t("Use /away watch NAME CALLS (1–10) or /away cancel."))
    if row:
        raise ValueError(t("A routine is active. Use /away cancel first."))
    profile = subagents.pending_profile(store, name)
    print(t("  After /diff FILE, ask before each local review. No writes."))
    print(f"  {name} · {count}")
    if yes(t("Enable this routine for this project?")):
        with store.db as db:
            added = db.execute(
                "INSERT OR IGNORE INTO diff_reviews "
                "SELECT project,name,?,? FROM local_reviewers WHERE project=? AND name=? "
                "AND role=? AND access=? AND provider=? AND model=?",
                (int(count), secrets.token_hex(16), store.key, *profile),
            )
            if not added.rowcount:
                raise ValueError(t("Agent changed. Check /agents list."))
    show_watch(store)


def after_diff(session, path, yes):
    """One explicit file, one approved attempt. Never interpret model output."""
    from continuum_code.agents import subagents

    store = session.store
    row = watch_row(store)
    if not row:
        return
    show_watch(store)

    def approve(question):
        if not yes(question):
            return False
        # Reserve before inference. A cancelled/replaced routine cannot spend.
        with store.db as db:
            used = db.execute(
                "UPDATE diff_reviews SET remaining=remaining-1 "
                "WHERE project=? AND token=? AND remaining BETWEEN 1 AND 10",
                (store.key, row["token"]),
            )
            db.execute("DELETE FROM diff_reviews WHERE project=? AND remaining=0",
                       (store.key,))
        if not used.rowcount:
            print(t("  Routine cancelled or budget exhausted."))
        return bool(used.rowcount)

    subagents.profile_command(session, "use", f'{row["agent"]} pending {path}', approve)


def command(session, text, yes):
    action, _, value = text.partition(" ")
    value = value.strip()
    if not text:
        show_watch(session.store)
        return summary(session)
    if action in ("watch", "cancel"):
        return watch(session, action, value, yes)
    with _alone(session.store):
        if action in ("add", "remove") and goals._id(value):
            if action == "add":
                return add(session, int(value))
            if not any(row["goal"] == int(value) for row in rows(session.store)):
                raise ValueError("This plan is not in the queue.")
            if yes(
                t(
                    "Remove plan {value} from the queue, with its saved result?",
                    value=value,
                )
            ):
                _remove(session.store, int(value))
                print(t("  Removed. The plan itself stays in /goal."))
            return None
        if action == "start":
            return start(session, value, yes)
        if action == "review" and not value:
            return review(session, yes)
    raise ValueError(USAGE)
