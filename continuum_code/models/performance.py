"""How each local model really performs here, and which one to use for what.

Every value says where it comes from. Measured values come from your replies or
from /eval on this computer. Estimates come from published sizes. Nothing is
sent, and no model changes without your answer.
"""

import json
import statistics
import time

from continuum_code.core import telemetry
from continuum_code.memory import observations
from continuum_code.models import eval_cases, evaluation, model_fit
from continuum_code.models.eval_tasks import TASKS
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import plural, said, t
from continuum_code.workspace.workspace import clean, redact

USAGE = "Use /tune, /tune setup, /tune best or /tune compare MODEL MODEL."
KEEP = 60
FEW = 5
GOALS = {
    "change": ("Write or change code", ("add", "create", "careful", "spanish")),
    "fix": ("Find and fix a bug", ("fix", "logic", "locate")),
    "hard": ("Long or multi-file work", ("hard", "multi")),
}
CHAT = "Talk and study"


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS model_speed(
        id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL,
        provider TEXT NOT NULL, model TEXT NOT NULL,
        wait REAL NOT NULL, words REAL, tokens INTEGER)""")


def save(store):
    """Keep only times and counts of the replies you already asked for."""
    rows = observations.take()
    if not rows:
        return
    with store.db:
        store.db.executemany(
            "INSERT INTO model_speed(created,provider,model,wait,words,tokens)"
            " VALUES(?,?,?,?,?,?)",
            rows,
        )
        for provider, model in {row[1:3] for row in rows}:
            store.db.execute(
                """DELETE FROM model_speed WHERE provider=? AND model=? AND id NOT IN(
                   SELECT id FROM model_speed WHERE provider=? AND model=?
                   ORDER BY id DESC LIMIT ?)""",
                (provider, model, provider, model, KEEP),
            )


def speed(store, provider, model):
    """Median wait and writing speed, with how many replies support them."""
    rows = store.db.execute(
        "SELECT wait,words,tokens FROM model_speed WHERE provider=? AND model=?",
        (provider, model),
    ).fetchall()
    if not rows:
        return None
    # A very short reply says little about writing speed.
    rates = [r["tokens"] / r["words"] for r in rows if r["words"]]
    return (
        statistics.median(r["wait"] for r in rows),
        statistics.median(rates) if rates else None,
        len(rows),
    )


def rates(row, kinds):
    """Tasks solved among these kinds in one /eval run."""
    results = json.loads(row["results"])
    names = [t.name for t in TASKS if t.kind in kinds and t.name in results]
    return sum(results[n][0] == "pass" for n in names), len(names)


def measured(store, provider):
    return {
        row["model"]: row
        for row in evaluation.latest(store)
        if row["provider"] == provider
    }


def ranking(store, provider, names, goal, prefer="results"):
    """Order models by what was measured. Unmeasured models are never ranked."""
    rows = measured(store, provider)
    kinds = GOALS[goal][1]
    found = []
    for name in names:
        if row := rows.get(name):
            good, total = rates(row, kinds)
            whole = evaluation.passed(json.loads(row["results"]))
            found.append((name, good, total, whole, row["seconds"]))
    found.sort(key=lambda r: (-r[1], -r[3], r[4], r[0]))
    if prefer != "results" and found:
        # A faster model is only worth it when it keeps most of the results.
        close = [r for r in found if r[1] >= found[0][1] * 0.8]
        close.sort(key=lambda r: (r[4], -r[1], r[0]))
        found = close + [r for r in found if r not in close]
    return found


def close_call(store, provider, first, second, goal):
    """Whether the difference between two models can be chance."""
    rows = measured(store, provider)
    a, b = (json.loads(rows[n]["results"]) for n in (first, second))
    names = [t.name for t in TASKS if t.kind in GOALS[goal][1]]
    won = sum(a[n][0] == "pass" != b[n][0] for n in names)
    lost = sum(b[n][0] == "pass" != a[n][0] for n in names)
    return evaluation.chance(won, lost) >= 0.05


def _age(created):
    days = int((time.time() - created) // 86400)
    return (
        "today"
        if days < 1
        else t("{days} day{value} ago", days=days, value="s" * (days != 1))
    )


def _name(text):
    return clean(redact(text))


def machine():
    try:
        return model_fit.detect()
    except ValueError:
        return None


def _entry(name):
    return next((e for e in model_fit.CATALOG if model_fit.installed(e, [name])), None)


def facts(session, provider, name, mac):
    """What is known about one model. Each line starts with its source."""
    store = session.store
    entry = _entry(name)
    if known := speed(store, provider, name):
        wait, rate, count = known
        few = t(" · few replies yet") if count < FEW else ""
        yield (
            t("Measured  ")
            + (t("writes {rate:.0f} tokens/s · ", rate=rate) if rate else "")
            + plural(
                count,
                "first word in {wait:.1f} s · {count} reply{few}",
                "first word in {wait:.1f} s · {count} replies{few}",
                wait=wait,
                few=few,
            )
        )
    elif entry and mac and (rate := model_fit.speed(entry, mac)):
        yield t(
            "Estimate  writes about {rate}{value} tokens/s",
            rate=rate,
            value="+" if rate == 100 else "",
        )
    else:
        yield t("No data   speed · send it a message to measure")
    if row := measured(store, provider).get(name):
        results = json.loads(row["results"])
        yield (
            t(
                "Measured  {results}/{results2} in /eval · {seconds:.0f} s · {created}",
                results=evaluation.passed(results),
                results2=len(results),
                seconds=row["seconds"],
                created=_age(row["created"]),
            )
        )
    else:
        # Companion has no code tools, so it cannot measure code.
        where = "/profile balanced, then " if session.profile.chat else ""
        yield t(
            "No data   results · {where}/eval run {name}", where=where, name=_name(name)
        )
    size = entry and (entry.mlx or entry.gguf)
    needed = model_fit.needed_mb(size) if size else evaluation.size_mb(name)
    if needed:
        fit = f", {t(model_fit.verdict(needed, mac.limit))}" if mac else ""
        yield t(
            "Estimate  about {value:.0f} GB of memory{fit}",
            value=needed / 1024,
            fit=fit,
        )


def _computer(mac):
    if mac:
        parts = [
            mac.chip or t("This Mac"),
            t("{value:.0f} GB memory", value=mac.memory / 1024),
            t("models can use about {value:.0f} GB", value=mac.limit / 1024),
        ]
    else:
        memory, cores, _ = telemetry.hardware()
        parts = [
            t("{value:.0f} GB memory", value=memory / 1024)
            if memory
            else t("Memory unknown"),
            t("{cores} CPU cores", cores=cores) if cores else t("CPU unknown"),
        ]
    pressure = telemetry.hardware()[2]
    if pressure is not None and pressure != 1:
        parts.append(t("memory is under pressure, close other apps"))
    return " · ".join(parts)


def _installed(session):
    from continuum_code.models.providers import LOCAL, models

    provider = session.model.provider
    if provider not in LOCAL:
        provider = "LM Studio"
    try:
        return provider, models(provider), ""
    except ValueError:
        return (
            provider,
            [],
            t(
                "{provider} is not running. Showing saved measurements.",
                provider=provider,
            ),
        )


def _suggestions(store, provider, names, prefer="results"):
    for goal, (label, _) in GOALS.items():
        label = t(label)
        found = ranking(store, provider, names, goal, prefer)
        if not found:
            yield t("    {label} · no data", label=label)
            continue
        name, good, total, *_ = found[0]
        note = ""
        if len(found) == 1:
            note = t(" · only model measured")
        elif close_call(store, provider, name, found[1][0], goal):
            note = t(" · close to {value}, can be chance", value=_name(found[1][0]))
        yield f"    {label} · {_name(name)} · {good}/{total}{note}"
    quick = [
        (known[1], name)
        for name in names
        if (known := speed(store, provider, name)) and known[1] and known[2] >= FEW
    ]
    if quick:
        rate, name = max(quick)
        yield t(
            "    {chat} · {name} · writes fastest, {rate:.0f} tokens/s",
            chat=t(CHAT),
            name=_name(name),
            rate=rate,
        )
    else:
        yield t("    {chat} · no data", chat=t(CHAT))
    yield t("    /eval has no conversation tasks, so for talking only speed counts.")


def panel(session):
    store, mac = session.store, machine()
    provider, names, problem = _installed(session)
    yield t("  Performance on this computer")
    yield "  " + _computer(mac)
    if problem:
        yield "  " + problem
        names = sorted(
            measured(store, provider).keys()
            | {
                row[0]
                for row in store.db.execute(
                    "SELECT DISTINCT model FROM model_speed WHERE provider=?",
                    (provider,),
                )
            }
        )
    order = sorted(names, key=lambda n: (n != session.model.name, n))
    for name in order[:8]:
        active = t(" · in use") if name == session.model.name else ""
        yield f"\n  {_name(name)}{active}"
        for line in facts(session, provider, name, mac):
            yield "    " + line
    if len(order) > 8:
        yield t("\n  … and {value} more models", value=len(order) - 8)
    if order:
        yield t("\n  Best measured here")
        yield from _suggestions(store, provider, order)
    yield t("\n  /tune setup to choose step by step · /tune compare MODEL MODEL")


def _match(names, text):
    if text in names:
        return text
    found = [n for n in names if text.casefold() in n.casefold()]
    if len(found) == 1:
        return found[0]
    raise ValueError(
        f"{'Several models match' if found else 'No model matches'} {clean(text)}. "
        "Copy the name from /tune."
    )


def compare(session, first, second):
    """Two models side by side, only where the same tests were used."""
    store = session.store
    provider, names, _ = _installed(session)
    rows = measured(store, provider)
    names = list(dict.fromkeys([*names, *rows]))
    first, second = _match(names, first), _match(names, second)
    if first == second:
        raise ValueError("Choose two different models.")
    mac = machine()
    for letter, name in (("A", first), ("B", second)):
        yield f"  {letter} · {_name(name)}"
        for line in facts(session, provider, name, mac):
            yield "    " + line
    if first in rows and second in rows:
        old, new = rows[first], rows[second]
        a, b = json.loads(old["results"]), json.loads(new["results"])
        if old["settings"] != new["settings"]:
            keys = ("window", "attempts")
            one, other = json.loads(old["settings"]), json.loads(new["settings"])
            if any(one.get(k) != other.get(k) for k in keys):
                yield t("  Not equal conditions · context or attempts were different.")
        if old["version"] != new["version"]:
            yield t("  Measured with different versions of PatchDawn.")
        yield t("  Solved by kind of work")
        for label, kinds in GOALS.values():
            label = t(label)
            (x, total), (y, _) = rates(old, kinds), rates(new, kinds)
            yield f"    {label} · A {x}/{total} · B {y}/{total}"
        only = [
            [n for n in a if x[n][0] == "pass" != y.get(n, [""])[0]]
            for x, y in ((a, b), (b, a))
        ]
        for letter, tasks in zip("AB", only, strict=True):
            if tasks:
                yield t("  Only {letter} solves · ", letter=letter) + ", ".join(tasks)
        if evaluation.chance(*map(len, only)) >= 0.05:
            yield t("  This difference can be chance. Measure both again to be sure.")
        else:
            yield t("  This difference is unlikely to be chance.")
    else:
        yield t("  Results cannot be compared until both have /eval run MODEL.")
    if not session.profile.chat:
        yield from eval_cases.versus(store, provider, first, second)


def _pick(title, options):
    print("  " + title)
    for number, text in enumerate(options, 1):
        print(f"    [{number}] {text}")
    answer = view.ask(t("Choice [Enter to cancel] › ")).strip()
    if answer.isascii() and answer.isdigit() and 1 <= int(answer) <= len(options):
        return int(answer) - 1
    return None


def setup(session, yes):
    """Ask two questions, measure what is missing if you want, then propose."""
    from continuum_code.core.app import remember_model
    from continuum_code.models.providers import Model

    store, mac = session.store, machine()
    print("  " + _computer(mac))
    provider, names, problem = _installed(session)
    if problem or not names:
        raise ValueError(
            f"{provider} shows no models. Open it, start its server and use /setup. "
            "/fit suggests what to download."
        )
    goals = [*GOALS]
    use = _pick(
        t("What will you use it for the most?"),
        [t(CHAT), *(t(label) for label, _ in GOALS.values())],
    )
    if use is None:
        return
    wish = _pick(
        t("What matters more?"),
        [t("Better results"), t("Quicker replies"), t("Save battery")],
    )
    if wish is None:
        return
    if use:
        rows = measured(store, provider)
        # Never load a model that this computer cannot hold just to measure it.
        waiting = [n for n in names if n not in rows and fits(n, mac)]
        if waiting and not session.profile.chat:
            print(
                t(
                    "  Not measured yet · {value}",
                    value=", ".join(map(_name, waiting[:4])),
                )
            )
            for name in waiting[:4]:
                evaluation.command(session, "run " + name, yes)
        found = ranking(
            store, provider, names, goals[use - 1], "results" if not wish else "speed"
        )
        if not found:
            print(t("  No measurements, so there is nothing honest to recommend yet."))
            print(t("  /eval run MODEL measures one. /fit shows estimates by size."))
            return
        name, good, total, *_ = found[0]
        reason = t(
            "solved {good} of {total} tasks of this kind here", good=good, total=total
        )
        if len(found) > 1 and close_call(
            store, provider, name, found[1][0], goals[use - 1]
        ):
            reason += t(", close to {value}", value=_name(found[1][0]))
    else:
        quick = [(s[1] or 0, n) for n in names if (s := speed(store, provider, n))]
        if not quick:
            print(t("  No replies measured yet. Send a few messages and come back."))
            return
        rate, name = max(quick)
        reason = t("writes {rate:.0f} tokens/s here, the fastest measured", rate=rate)
        if not wish:
            print(t("  Conversation quality is not measured. Trust your own opinion."))
    print(
        t(
            "\n  Suggested · {name}\n    Because it {reason}.",
            name=_name(name),
            reason=said(reason),
        )
    )
    if Model(provider, name) == session.model:
        print(t("  You already use it."))
    elif yes(t("Use {name} now and remember it?", name=_name(name))):
        session.model = Model(provider, name)
        remember_model(session.model)
        session.prompt_tokens = None
        print(t("  ✓ Local model saved ·"), _name(name))
    if (
        wish == 2
        and not session.preferences.options["low_power"]
        and yes(t("Turn on low power, with less animation and one task at a time?"))
    ):
        session.preferences.update({"low_power": True})
        print(t("  ✓ Low power on · /settings to turn it off"))


def fits(name, mac):
    entry = _entry(name)
    size = entry and (entry.mlx or entry.gguf)
    needed = model_fit.needed_mb(size) if size else evaluation.size_mb(name)
    return not (needed and mac) or model_fit.verdict(needed, mac.limit) != "too large"


def command(session, arg, yes):
    action, _, value = arg.partition(" ")
    if not arg:
        with view.working(t("Local models")):
            lines = "\n".join(panel(session)).split("\n")
        view.details(lines)
    elif arg == "setup":
        setup(session, yes)
    elif arg == "best":
        provider, names, problem = _installed(session)
        if problem:
            print("  " + problem)
        names = names or list(measured(session.store, provider))
        print(t("  Best measured here"))
        print("\n".join(_suggestions(session.store, provider, names)))
    elif action == "compare" and len(value.split()) == 2:
        view.details(list(compare(session, *value.split())))
    else:
        raise ValueError(USAGE)
