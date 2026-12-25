"""Coordinate independent local calls. Only the CLI can stage a change or run suites."""

import ast
import functools
import hashlib
import json
import time

from continuum_code.agents.parallel_edits import messages, replacement, tasks
from continuum_code.agents.review import check_sensitive, review_messages, review_text
from continuum_code.agents.subagents import (
    MAX_BYTES,
    OUTPUT_LIMIT,
    SECONDS,
    DeadlineReached,
    deadline,
    messages_for,
    reply_text,
)
from continuum_code.core import activity, task_resources, witness
from continuum_code.core import tasks as journal
from continuum_code.execution import project_tests
from continuum_code.execution.runner import Reached, fix_evidence, test
from continuum_code.memory.context_window import Budget
from continuum_code.models.providers import LOCAL, ask, models, usable_model
from continuum_code.security.exclusions import Exclusions
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import (
    PROTECTED,
    clean,
    redact,
    safe_name,
    snapshot,
    validate,
)


def test_prompt(name, goal):
    # Build the test oracle from requirements alone. The original can be faulty.
    return [
        {
            "role": "system",
            "content": (
                "Design black-box tests using the given specification. It suffices "
                'for examples. You never need source code. Return JSON with "cases" and "reply". '
                'Propose three distinct cases. Each case has two strings. "args" '
                'contains the JSON list of positional arguments. "expected" contains '
                'the JSON result. To subtract 3 from 8 use {"args":"[8,3]","expected":"5"}. '
                "Include the requested example. For an integer threshold N, "
                "choose ascending inputs N-1, N, N+1. Include one below "
                "and one above the threshold. Keep the argument count. "
                "Never include variable names, files or comments as arguments. "
                "Explain what to check in one sentence in reply. Include any numeric "
                "example provided. Never ask for files. You have not run tests."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {"file": name, "objective": goal}, ensure_ascii=False
            ),
        },
    ]


def changed_arity(name, before, after):
    """Check simple module-level functions only. No imports or evaluation."""
    if not name.endswith(".py"):
        return None
    try:
        left, right = ast.parse(before).body, ast.parse(after).body
        if len(left) != len(right):
            return None
        changed = [(a, b) for a, b in zip(left, right) if ast.dump(a) != ast.dump(b)]
    except (ValueError, SyntaxError, RecursionError):
        return None
    if len(changed) != 1:
        return None
    old, new = changed[0]
    if not isinstance(old, ast.FunctionDef) or not isinstance(new, ast.FunctionDef):
        return None
    args = new.args
    if (
        old.name != new.name
        or old.decorator_list
        or new.decorator_list
        or args.defaults
        or args.vararg
        or args.kwarg
        or args.kwonlyargs
    ):
        return None
    return len(args.posonlyargs) + len(args.args)


def suggested_cases(result, arity=None):
    """Render data only. Never evaluate suggestions or interpolate them into tests."""
    items = result.get("cases")
    if not isinstance(items, list) or len(items) > 3:
        raise ValueError("Invalid example list.")
    note = reply_text(result)
    check_sensitive(note)
    rows = []
    seen = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"args", "expected"}:
            raise ValueError("Incomplete case.")
        fields = []
        for key in ("args", "expected"):
            raw = item[key]
            if not isinstance(raw, str) or len(raw) > 300:
                raise ValueError("Invalid example value.")
            value = json.loads(raw)
            text = json.dumps(
                value, ensure_ascii=False, sort_keys=True, allow_nan=False
            )
            if not text.isprintable() or len(text) > 300:
                raise ValueError("Invalid example value.")
            check_sensitive(raw, text, str(value))
            if key == "args":
                if not isinstance(value, list) or (
                    arity is not None and len(value) != arity
                ):
                    raise ValueError("Incompatible arguments.")
                arity = len(value)
            fields.append(text)
        args, expected = fields
        if args in seen:
            raise ValueError("Duplicate example.")
        seen.add(args)
        rows.append(f"Input · {args} → Expected · {expected}")
    if not rows:
        rows.append("No concrete examples.")
    return "\n".join([*rows, note])


def tasks_for_team(arg):
    if arg == "pair" or (arg.startswith("pair ") and arg.count(" | ") != 1):
        jobs = tasks(arg[4:].strip(), command="/team pair")
        if jobs and jobs[0][0] == jobs[1][0]:
            raise ValueError(
                "Choose two different files. Use /parallel for two sections of one file."
            )
        return jobs
    if arg:
        name, _, goal = arg.partition(" | ")
    else:
        print(
            t(
                "  /team file | goal · /team pair for two files · /team last to restore the report"
            )
        )
        name = console_view.ask(t("  Existing file [Enter to cancel] › ")).strip()
        if not name:
            return None
        goal = console_view.ask(
            t("  Goal and expected example [Enter to cancel] › ")
        ).strip()
        if not goal:
            return None
    name, goal = name.strip(), goal.strip()
    if not safe_name(name) or PROTECTED.search(name):
        raise ValueError("Choose an editable file from /files.")
    if not goal or not goal.isprintable() or len(goal) > 500:
        raise ValueError("Use /team file | goal with 1 to 500 characters.")
    check_sensitive(name, goal)
    return [(name, goal)]


def show_last(session):
    for entry in reversed(session.history):
        if "team" in entry:
            report = entry["team"]
            rules = Exclusions(session.root)
            paths = report.get("paths") or [report["path"]]
            if any(rules.blocked(path) for path in paths):
                raise ValueError("Report file excluded.")
            print(t("  Historical report · current state unverified"))
            for line in "\n".join(report["steps"]).splitlines():
                print("  │", clean(line))
            print(
                t(
                    "  {calls}/{value} queries started · {elapsed:.1f} s query time",
                    calls=report["calls"],
                    value=4 * len(paths),
                    elapsed=report["elapsed"],
                )
            )
            return
    print(t("  No team reports in this session."))


class Team:
    def __init__(self, session, jobs):
        self.session = session
        self.jobs = jobs
        self.limit = 4 * len(jobs)
        self.model, self.mode = session.model, session.mode
        self.base = snapshot(session.root)
        if any(name not in self.base for name, _ in jobs):
            raise ValueError("File missing, excluded or sensitive. Check /files.")
        self.edit_prompts = {
            name: messages(name, goal, self.base[name]) for name, goal in jobs
        }
        self.proposed = {}
        self.steps = [f"{self.model.provider} · {self.model}"]
        self.steps.extend(f"{name} · {goal}" for name, goal in jobs)
        self.initial_history = list(session.history)
        self.elapsed = 0
        self.previous_calls = self.previous_seconds = 0
        self.calls = 0
        self.done = 0
        self.drafts = {}
        self.baseline_done = False
        self.source = fingerprint(self.base)

    def pending(self, updates):
        return {name: [self.base[name], text] for name, text in updates.items()}

    def guard(self, *, project=False):
        s = self.session
        if self.model != s.model or self.mode != s.mode:
            raise ValueError("Authorized model or mode changed.")
        with s.store.exclusive():
            s.store.check_revision()
            for name, _ in self.jobs:
                validate(s.root, name, self.base[name])
            if s.pending() != self.pending(self.proposed):
                raise ValueError("Proposals changed during the task.")
            if project and snapshot(s.root) != self.base:
                raise ValueError("Project changed. Check /diff and tests.")

    def record(self, summary, *, proposal=None, verified=None, step="team"):
        # Update the same checkpoint. Free-form model output stays in metadata
        # on the local machine and is never part of the next agent's prompt.
        s = self.session
        steps = self.steps + [summary]
        paths = [name for name, _ in self.jobs]
        new = self.proposed if proposal is None else proposal
        files = {**self.base, **new}
        entry = {
            "role": "assistant",
            "content": f"Team · {', '.join(paths)} · {summary.splitlines()[0]}",
            "task_id": s.task_id,
            "team": {
                "jobs": [list(job) for job in self.jobs],
                "source": self.source,
                "done": self.done,
                "drafts": dict(self.drafts) if not new else {},
                "baseline_done": self.baseline_done,
                "path": paths[
                    0
                ],  # Older clients expect this field for single-file reports.
                "paths": paths,
                "steps": steps,
                "calls": self.calls + self.previous_calls,
                "elapsed": self.elapsed + self.previous_seconds,
                "verified": verified,
                "snapshot": fingerprint(files) if verified else None,
            },
        }
        # The synchronous command owns the last two entries until it returns.
        history = list(self.initial_history)
        command = "/team pair " if len(paths) == 2 else "/team "
        args = " | ".join(f"{name} | {goal}" for name, goal in self.jobs)
        history.append({"role": "user", "content": command + args})
        if new:
            entry["implementation"] = [self.model.provider, self.model.name]
        history.append(entry)
        self.guard()
        s.store.save(history, self.pending(new), task=s.task_id, step=step)
        s.history, s.base, s.files = history, self.base, files
        self.proposed, self.steps = new, steps
        first, *rest = summary.splitlines()
        for line in (said(first), *rest):  # The rest can be text of the AI.
            print("  │", line)

    def query(self, label, prompt, **options):
        remaining = SECONDS - self.elapsed
        if remaining <= 0 or self.calls >= self.limit:
            raise DeadlineReached
        print(
            t(
                "  [{value}/{limit}] {label} · Ctrl+C cancels",
                value=self.calls + 1,
                limit=self.limit,
                label=label,
            ),
            flush=True,
        )
        start = time.monotonic()
        try:
            with deadline(remaining):
                self.guard()
                budget = Budget.for_model(self.model)
                if budget.cost(prompt) > budget.capacity:
                    raise ValueError("Query exceeds local model context.")
                if self.model.name not in models(self.model.provider):
                    raise ValueError("Local model unavailable. Check /doctor.")
                self.guard()
                self.calls += 1
                activity.role(label.partition(" · ")[0])
                result = ask(self.model, prompt, **options)
        finally:
            self.elapsed += time.monotonic() - start
        self.guard()
        return result

    def analyze(self, changes):
        for index, (name, goal) in enumerate(self.jobs):
            if index < self.done:
                continue
            prompt = messages_for("plan", name, self.base[name], goal)
            result = self.query(
                f"Architecture · {name}",
                prompt,
                review_only=True,
                output_limit=OUTPUT_LIMIT,
            )
            plan = reply_text(result)
            check_sensitive(plan)
            self.done += 1
            self.record(f"Suggested plan · {name}\n" + plan)

        # A partial pair is metadata only. Stage both paths together.
        if not self.proposed:
            for name, _ in self.jobs:
                if name in self.drafts:
                    continue
                result = self.query(
                    f"Implementation · {name}",
                    self.edit_prompts[name],
                    edit_path=name,
                    output_limit=1200,
                )
                new = replacement(name, self.base[name], result, changes).proposed
                if len(new.encode()) > MAX_BYTES:
                    raise ValueError("Proposal exceeds review limit.")
                self.drafts[name] = new
                self.done += 1
                if len(self.drafts) < len(self.jobs):
                    self.record(f"Draft saved · {name} · waiting for the pair")
            changes(
                self.base,
                [
                    {"file": n, "before": self.base[n], "after": text}
                    for n, text in self.drafts.items()
                ],
            )
            self.record("Proposal saved · unapplied", proposal=self.drafts)
            self.session.preview()

        for index, (name, goal) in enumerate(self.jobs):
            offset = 2 * len(self.jobs) + index * 2
            if self.done < offset + 2:
                self.review(name, goal, design=self.done == offset)

    def review(self, name, goal, *, design=True):
        arity = changed_arity(name, self.base[name], self.proposed[name])
        if design:
            design_prompt = test_prompt(name, goal)
            if arity is not None:
                design_prompt[0]["content"] += (
                    f" Each args string must encode exactly {arity} positional arguments as a JSON array. Never include expected outputs or thresholds as extra arguments."
                )
            result = self.query(
                f"Test design · {name}",
                design_prompt,
                design_cases=True,
                review_only=True,
                output_limit=OUTPUT_LIMIT,
            )
            try:
                cases = suggested_cases(result, arity)
            except (ValueError, RecursionError):
                cases = "Cases omitted · invalid, duplicate or sensitive response."
                if arity is not None:
                    cases += f" Expected positional arguments · {arity}."
            self.done += 1
            self.record(
                f"Suggested cases based only on the goal · {name} · unexecuted\n"
                + cases
            )

        prompt, evidence = review_messages(
            name, goal, self.base[name], self.proposed[name]
        )
        if arity is not None:
            prompt[0]["content"] += (
                f" The function accepts exactly {arity} positional arguments. "
                "Encode only the requested input in example as a JSON array. "
                "Exclude comparison thresholds and expected outputs from that array."
            )
        if arity == 1:
            prompt[0]["content"] += (
                ' For one input such as 7 write "[7]" in example. Use the input from the goal.'
            )
        prompt[-1]["content"] += (
            "\nDry-run the example in the goal. Fill example with a JSON input array "
            "and result with the actual predicted output. Keep both fields free of source code."
        )
        result = self.query(
            f"Review · {name}",
            prompt,
            review_only=True,
            review_lines=tuple(evidence),
            output_limit=OUTPUT_LIMIT,
        )
        try:
            opinion = review_text(result, evidence)
            if arity is not None:
                example = json.loads(result["example"])
                if not isinstance(example, list) or len(example) != arity:
                    raise ValueError("Incompatible example.")
        except (ValueError, RecursionError):
            self.done += 1
            self.record(f"Incomplete review · invalid or sensitive response · {name}")
        else:
            self.done += 1
            self.record(f"Reviewer feedback · {name}\n" + opinion)

    def verify(self, confirm):
        runners = project_tests.suites(self.session, self.base)
        if not runners:
            self.record("No supported tests · change unverified", step="proposal")
            return
        if project_tests.scripts(self.session, self.base) != project_tests.scripts(
            self.session, {**self.base, **self.proposed}
        ):
            self.record(
                "Test inputs changed. Review /diff and authorize /test separately.",
                step="proposal",
            )
            return
        names = project_tests.describe_suites(self.session, self.base)
        print(t("  Only project tests will run. Review code before accepting."))
        question = t(
            "Run {names} in two restricted copies, before and after?", names=names
        )
        if self.baseline_done:
            question = t(
                "Run {names} on the remaining proposal in a restricted copy?",
                names=names,
            )
        if not confirm(question):
            self.record("Tests declined · change unverified", step="proposal")
            return
        baseline = None
        compare = not self.baseline_done and project_tests.comparable(
            self.session, self.base, {**self.base, **self.proposed}
        )
        for label, files in (
            ("Before", self.base),
            ("Proposal", {**self.base, **self.proposed}),
        ):
            if label == "Before" and self.baseline_done:
                continue
            self.guard(project=True)
            print(f"  {label} · {names}", flush=True)
            report = Reached(compare=True) if compare else None
            run = functools.partial(test, reached=report) if report else test
            passed, log = project_tests.run(self.session, files, run)
            witness.tests(passed, log, f"{label.lower()} · {names}")
            self.guard(project=True)
            self.baseline_done = True
            outcome = "passed" if passed else "failed or incomplete"
            detail = ""
            if label == "Before":
                baseline = report
            else:
                detail = "\n" + fix_evidence(baseline, report, passed)
            self.record(
                f"{label} · {outcome} · {names}" + detail,
                verified=passed if label == "Proposal" else None,
                step=("verified" if passed else "failed")
                if label == "Proposal"
                else "team",
            )
        print(t("  Coverage limited to existing tests. Review suggested cases."))


CHECK_VERSION = "v2:"


def fingerprint(files):
    """Identify the exact text tree passed to the test runner."""
    # A passing rc.4 run may have missed nested unittest files.
    digest = hashlib.sha256()
    for path, text in sorted(files.items()):
        for value in (path, text):
            data = value.encode()
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
    return CHECK_VERSION + digest.hexdigest()


def latest_check(history):
    """A later /test supersedes only the check for its own team proposal."""
    check = None
    for entry in reversed(history):
        if "pending_test" in entry and check is None:
            check = (entry["pending_test"], entry.get("tested_snapshot"))
        if "implementation" in entry:
            if "team" in entry:
                report = entry["team"]
                return check or (report.get("verified"), report.get("snapshot"))
            return check or (None, None)
    return None


def apply_warnings(session, name):
    """Why this proposal is not proven, in the English that the record keeps."""
    check = latest_check(session.history)
    if check is None:
        return []
    passed, tested = check
    warnings = []
    if name and len(session.pending()) > 1:
        warnings.append(
            "Partial application. Combined tests do not cover this change independently."
        )
    if passed is False:
        warnings.append("Tests failed or incomplete.")
    elif not passed or not tested or not tested.startswith(CHECK_VERSION):
        warnings.append("Unverified proposal.")
    elif not warnings:
        current = snapshot(session.root)
        for path, (_, new) in session.review(name).items():
            current[path] = new
        if fingerprint(current) != tested:
            warnings.append("Project changed since testing. Run /test again.")
    return warnings


def apply_question(session, name):
    if warnings := apply_warnings(session, name):
        return " ".join(map(t, warnings)) + t(" Apply to original anyway?")
    return t("Apply to original?")


def team_command(session, arg, confirm, changes):
    if arg == "last":
        show_last(session)
        return
    if session.mode not in ("isolated", "direct") or session.pending():
        raise ValueError("Choose an editing mode with no pending proposals.")
    model = session.model
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError("Team requires a local model. Use /setup.")
    check_sensitive(model.name)
    jobs = tasks_for_team(arg)
    if not jobs:
        return
    team = Team(session, jobs)
    task_resources.preflight(team.limit)
    team.guard()
    print(t("  Local team ·"), team.steps[0])
    for line in team.steps[1:]:
        print("  ·", line)
    print(t("  Plan → edit → test design → review → optional tests"))
    print(
        t(
            "  {limit} independent queries · {seconds} s shared · no history or tools",
            limit=team.limit,
            seconds=SECONDS,
        )
    )
    print(
        t(
            "  Each query receives only its goal and path, with original or excerpts by role."
        )
    )
    if len(jobs) == 2:
        print(t("  Two files · joint proposal · combined tests"))
    print(
        t("  One isolated proposal · /apply requires confirmation even in Local mode")
    )
    print(t("  /team last keeps the report in local history."))
    if not confirm(t("Authorize these local model queries?")):
        print(t("  Cancelled before sending."))
        return
    title = "/team " + " | ".join(f"{name} | {goal}" for name, goal in jobs)
    with journal.execute(session, title, False, step="team"):
        team.record("Authorized local queries")
        run_team(team, confirm, changes)


def resume_team(session, number, confirm, changes):
    latest = next(
        (item for item in reversed(session.history) if not item.get("checkpoint")), {}
    )
    if latest.get("task_id") != number or "team" not in latest:
        raise ValueError("Team report changed. Review /team last before restarting.")
    report = latest["team"]
    team = Team(session, report["jobs"])
    if team.source != report["source"] or report["steps"][0] != team.steps[0]:
        raise ValueError("Project or model changed. Review /team last and /diff.")
    # Once a summary references the interrupted report, preserve that snapshot
    # and append the resumed result instead of overwriting numbered sources.
    if session.history[-1] is latest:
        team.initial_history = session.history[:-2]
    team.steps = report["steps"]
    team.previous_calls = report["calls"]
    team.previous_seconds = report["elapsed"]
    team.done = report["done"]
    team.drafts = report["drafts"].copy()
    team.baseline_done = report["baseline_done"]
    team.proposed = {name: pair[1] for name, pair in session.pending().items()}
    if team.done >= 2 * len(team.jobs) and set(team.proposed) != {
        name for name, _ in team.jobs
    }:
        raise ValueError("Proposal changed. Review /diff.")
    team.guard(project=True)
    # Resumption grants a new bounded time window only for outstanding roles.
    team.limit -= team.done
    if team.limit:
        task_resources.preflight(team.limit)
        print(t("  Local team ·"), clean(team.steps[0]))
        for path, goal in team.jobs:
            print("  ·", clean(path), clean(goal))
        if not confirm(
            t(
                "Authorize {limit} remaining local queries within {seconds} s?",
                limit=team.limit,
                seconds=SECONDS,
            )
        ):
            session.task_action = "/pause"
            return
    run_team(team, confirm, changes)


def run_team(team, confirm, changes):
    session = team.session
    try:
        team.analyze(changes)
        team.verify(confirm)
    except (KeyboardInterrupt, DeadlineReached, OSError, ValueError) as exc:
        session.task_action = session.task_action or "/pause"
        status = "Interrupted"
        if isinstance(exc, KeyboardInterrupt):
            status = "Cancelled"
        elif isinstance(exc, DeadlineReached):
            status = "Timed out"
        if isinstance(exc, (OSError, ValueError)):
            print("  ×", redact(clean(exc))[:300])
        activity.note(status)
        team.record(f"{status} · incomplete verification")
    finally:
        print(
            t(
                "  {calls}/{limit} queries started · {elapsed:.1f} s query time · /team last",
                calls=team.calls,
                limit=team.limit,
                elapsed=team.elapsed,
            )
        )
        if session.pending():
            print(t("  Unapplied · /diff · /test · /apply · /discard"))
