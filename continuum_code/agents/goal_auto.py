"""Run several approved goal steps in memory, then ask once before writing.

One confirmation covers only the listed steps, files, calls and minutes. Anything
else ends the run. Verified steps are replayed through the ordinary task journal,
so evidence, undo and recovery work as they do for /goal next.
"""

import ast
import json
import time
from dataclasses import dataclass

from continuum_code.agents import goals
from continuum_code.core import task_resources, witness
from continuum_code.memory import project_memory
from continuum_code.security.exclusions import Exclusions
from continuum_code.terminal.language import said, t
from continuum_code.workspace import project_rules
from continuum_code.workspace.edits import (
    Attempts,
    EditError,
    changes,
    failure_note,
    retry_note,
)
from continuum_code.workspace.workspace import clean, redact, validate

USAGE = "Use /goal auto ID [MINUTES] (1–30, default 10)."
CHANGED = "Project changed during the run. Nothing else applied."


class Stopped(Exception):
    """A limit or a new action ended the run. Verified earlier steps remain usable."""


@dataclass(frozen=True)
class Result:
    position: int
    prompt: str
    before: dict
    after: dict
    runners: tuple

    def items(self):
        return {
            name: (self.before.get(name), text)
            for name, text in self.after.items()
            if self.before.get(name) != text
        }


def _parse(value):
    number, _, minutes = value.partition(" ")
    minutes = minutes.strip() or "10"
    if not goals._id(number) or not goals._id(minutes) or int(minutes) > 30:
        raise ValueError(USAGE)
    return int(number), int(minutes)


def _step(session, pos, step, before, runners, decisions):
    from continuum_code.agents.team import fingerprint
    from continuum_code.execution import diagnostics, project_tests
    from continuum_code.execution.runner import test
    from continuum_code.execution.web_check import page_for
    from continuum_code.models.providers import propose

    prompt = goals.step_prompt(step)
    tree, error, tried = before, "", Attempts()
    attempts = session.preferences.options["attempts"]
    for attempt in range(1, attempts + 1):
        left = task_resources.timeout(3600)
        print(
            t(
                "  Step {pos} · attempt {attempt}/{attempts} · {value:.0f} min left",
                pos=pos,
                attempt=attempt,
                attempts=attempts,
                value=left / 60,
            ),
            flush=True,
        )
        result = propose(
            session.model,
            tree,
            [],
            prompt,
            error,
            **({"decisions": decisions} if decisions else {}),
            rules=project_rules.Rules(tree, session.store),
        )
        if not result.get("edits"):
            raise Stopped("The model proposed no changes.")
        try:
            proposed = changes(tree, result["edits"])
        except EditError as exc:
            note = tried.STALLED if tried.repeated(tree, result["edits"]) else ""
            error = note + retry_note(str(exc))
            continue
        touched = {n for n in proposed if proposed[n] != before.get(n)}
        if touched - set(step.paths):
            raise Stopped("The model tried to edit a file outside the plan.")
        rules = Exclusions(session.root)
        for name in touched:
            if rules.blocked(name):
                raise Stopped("A planned file is now excluded.")
            validate(session.root, name, session.base.get(name))
        tree = proposed
        try:
            for name in touched:
                if name.lower().endswith(".py"):
                    ast.parse(tree[name])
                elif name.lower().endswith(".json"):
                    json.loads(tree[name])
        except (ValueError, SyntaxError, RecursionError) as exc:
            error = failure_note(f"Syntax error in {name}: {exc}")
            continue
        pending = {n: (before.get(n), tree[n]) for n in touched}
        if page_for(tree, pending):
            raise Stopped("This step needs a browser check. Use /goal next.")
        found = project_tests.suites(session, tree)
        if not found:
            raise Stopped("No supported tests cover this step. Use /goal next.")
        if set(found) - set(runners):
            raise Stopped("The step added another test runner. Use /goal next.")
        if found == [project_tests.LABEL] and project_tests.scripts(
            session, tree
        ) != project_tests.scripts(session, before):
            raise Stopped("The step changes how tests run. Use /goal next.")
        if diagnostics.config(session, tree) != diagnostics.config(session, before):
            raise Stopped("The step changes how checks run. Use /goal next.")
        passed, log = project_tests.run(
            session, tree, test, limit=task_resources.timeout(project_tests.LIMIT)
        )
        witness.tests(passed, log, f"step {pos} · " + ", ".join(found))
        if passed and diagnostics.approved(session.store):
            outcome = diagnostics.assess(session, before, tree)
            diagnostics.show(outcome)
            if outcome.errors:
                error = failure_note(diagnostics.note(outcome.errors, tree))
                continue
        if passed:
            print(
                t(
                    "  ✓ Step {pos} verified in memory · {value}",
                    pos=pos,
                    value=fingerprint(tree)[3:11],
                )
            )
            return Result(pos, prompt, before, tree, tuple(found))
        note = tried.STALLED if tried.repeated(tree) else ""
        error = note + failure_note(redact(clean(log)))
    raise Stopped(f"No passing result after {attempts} attempts.")


def _run(session, number, minutes, queue, steps):
    """Return verified results and the reason for an early end, if any."""
    from continuum_code.execution import project_tests

    store = session.store
    goal = goals._find(store, number)
    options = session.preferences.options
    meter = task_resources.Meter(
        goal["call_limit"] - goal["calls_used"],
        options["output_cap"],
        minutes * 60,
        options["client_mb"],
        started=time.monotonic(),
    )
    limits = task_resources.current.set(meter)
    charge = task_resources.plan_charge.set(
        lambda count: goals.charge(store, number, count)
    )
    results, tree, reason = [], session.files, ""
    try:
        for pos in queue:
            step = steps[pos - 1]
            decisions, disputed = project_memory.lookup(store, step.text)
            if disputed:
                raise Stopped("A step conflicts with a project decision.")
            result = _step(
                session, pos, step, tree, project_tests.suites(session, tree), decisions
            )
            results.append(result)
            tree = result.after
    except (Stopped, ValueError, OSError, RuntimeError) as exc:
        reason = f"Stopped at step {pos}. " + clean(redact(str(exc)))
    finally:
        task_resources.plan_charge.reset(charge)
        task_resources.current.reset(limits)
        meter.elapsed = time.monotonic() - meter.started
        session.last_meter = meter
    return results, reason


def _apply(session, number, result):
    """Write one verified step through the same journal as /goal next."""
    from continuum_code.agents.team import fingerprint
    from continuum_code.core import tasks

    with tasks.execute(
        session, result.prompt, False, goal_step=(number, result.position), paid=True
    ) as task:
        if session.scan_project() != result.before:
            raise ValueError(CHANGED)
        session.base, session.files = result.before.copy(), result.after.copy()
        items = result.items()
        session.log("user", result.prompt, kind="goal_request")
        session.log(
            "assistant",
            "Proposal · "
            + json.dumps([{"file": n} for n in sorted(items)], ensure_ascii=False),
            kind="proposal",
            implementation=[session.model.provider, session.model.name],
            task_id=task,
        )
        session.save(step="proposal")
        session.log(
            "assistant",
            "OK · tests in a copy · " + ", ".join(result.runners),
            test_result=True,
            pending_test=True,
            tested_snapshot=fingerprint(result.after),
            web_page=None,
        )
        session.save(step="verified")
        session.integrate(automatic=True)


def command(session, value, yes):
    from continuum_code.core.app import diff_lines
    from continuum_code.execution import diagnostics, project_tests
    from continuum_code.terminal import console_view as view

    number, minutes = _parse(value)
    store = session.store
    goal, steps, states = goals.ready(session, number)
    queue = [pos for pos in goals._order(steps) if states[pos] != "done"]
    if any(not steps[pos - 1].paths for pos in queue):
        raise ValueError(
            "An automatic run needs explicit files in every remaining step. "
            "Set them with /goal edit in a draft, or use /goal next."
        )
    print(goals.show(store, number))
    session.reset()
    session.report_masks()
    # Stops here, before any inference, when an approved command is out of date.
    tests = project_tests.describe_suites(session, session.files)
    if tests:
        print(t("  Tests ·"), tests)
    if diagnostics.approved(store):
        diagnostics.current(session, session.files)
        print(t("  Checks ·"), diagnostics.names(store))
    calls = goal["call_limit"] - goal["calls_used"]
    if session.interactive:
        # The run itself never stops to ask.
        rules = project_rules.Rules(session.files, store, yes)
        paths = {path for pos in queue for path in steps[pos - 1].paths}
        rules.review(rules.applicable(paths))
    if not yes(
        t(
            "Run steps {value} in memory with local model {model}? Up to {minutes} min and {calls} calls. Your tests run the proposed code in a restricted copy. Your files stay unchanged until you review the result.",
            value=", ".join(map(str, queue)),
            model=clean(session.model),
            minutes=minutes,
            calls=calls,
        )
    ):
        return
    results, reason = _run(session, number, minutes, queue, steps)
    if reason:
        print("  ×", said(reason))
    if not results:
        print(t("  Nothing to apply. Files unchanged."))
        return
    if goals._find(store, number)["state"] != "active":
        raise ValueError("Plan is no longer active. Nothing applied.")
    if session.scan_project() != results[0].before:
        raise ValueError(CHANGED)
    # Every step is written separately, so show each one and not only the total.
    view.details(
        line
        for result in results
        for line in (
            f"Step {result.position}",
            *(
                line
                for name, (old, new) in sorted(result.items().items())
                for line in diff_lines(name, old, new)
            ),
        )
    )
    done = ", ".join(str(r.position) for r in results)
    if not yes(
        t(
            "Apply verified steps {done} to the original? Declining discards them.",
            done=done,
        )
    ):
        print(t("  Discarded. Files unchanged. The calls stay counted."))
        return
    session.mode = "isolated"
    for result in results:
        _apply(session, number, result)
    print(goals.show(store, number))
