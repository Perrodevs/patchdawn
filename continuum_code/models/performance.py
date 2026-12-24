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
    return "today" if days < 1 else f"{days} day{'s' * (days != 1)} ago"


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
        few = " · few replies yet" if count < FEW else ""
        yield (
            "Measured  "
            + (f"writes {rate:.0f} tokens/s · " if rate else "")
            + f"first word in {wait:.1f} s · {count} repl{'y' if count == 1 else 'ies'}{few}"
        )
    elif entry and mac and (rate := model_fit.speed(entry, mac)):
        yield f"Estimate  writes about {rate}{'+' if rate == 100 else ''} tokens/s"
    else:
        yield "No data   speed · send it a message to measure"
    if row := measured(store, provider).get(name):
        results = json.loads(row["results"])
        yield (
            f"Measured  {evaluation.passed(results)}/{len(results)} in /eval · "
            f"{row['seconds']:.0f} s · {_age(row['created'])}"
        )
    else:
        # Companion has no code tools, so it cannot measure code.
        where = "/profile balanced, then " if session.profile.chat else ""
        yield f"No data   results · {where}/eval run {_name(name)}"
    size = entry and (entry.mlx or entry.gguf)
    needed = model_fit.needed_mb(size) if size else evaluation.size_mb(name)
    if needed:
        fit = f", {model_fit.verdict(needed, mac.limit)}" if mac else ""
        yield f"Estimate  about {needed / 1024:.0f} GB of memory{fit}"


def _computer(mac):
    if mac:
        parts = [
            mac.chip or "This Mac",
            f"{mac.memory / 1024:.0f} GB memory",
            f"models can use about {mac.limit / 1024:.0f} GB",
        ]
    else:
        memory, cores, _ = telemetry.hardware()
        parts = [
            f"{memory / 1024:.0f} GB memory" if memory else "Memory unknown",
            f"{cores} CPU cores" if cores else "CPU unknown",
        ]
    pressure = telemetry.hardware()[2]
    if pressure is not None and pressure != 1:
        parts.append("memory is under pressure, close other apps")
    return " · ".join(parts)


def _installed(session):
    from continuum_code.models.providers import LOCAL, models

    provider = session.model.provider
    if provider not in LOCAL:
        provider = "LM Studio"
    try:
        return provider, models(provider), ""
    except ValueError:
        return provider, [], f"{provider} is not running. Showing saved measurements."


def _suggestions(store, provider, names, prefer="results"):
    for goal, (label, _) in GOALS.items():
        found = ranking(store, provider, names, goal, prefer)
        if not found:
            yield f"    {label} · no data"
            continue
        name, good, total, *_ = found[0]
        note = ""
        if len(found) == 1:
            note = " · only model measured"
        elif close_call(store, provider, name, found[1][0], goal):
            note = f" · close to {_name(found[1][0])}, can be chance"
        yield f"    {label} · {_name(name)} · {good}/{total}{note}"
    quick = [
        (known[1], name)
        for name in names
        if (known := speed(store, provider, name)) and known[1] and known[2] >= FEW
    ]
    if quick:
        rate, name = max(quick)
        yield f"    {CHAT} · {_name(name)} · writes fastest, {rate:.0f} tokens/s"
    else:
        yield f"    {CHAT} · no data"
    yield "    /eval has no conversation tasks, so for talking only speed counts."


def panel(session):
    store, mac = session.store, machine()
    provider, names, problem = _installed(session)
    yield "  Performance on this computer"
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
        active = " · in use" if name == session.model.name else ""
        yield f"\n  {_name(name)}{active}"
        for line in facts(session, provider, name, mac):
            yield "    " + line
    if len(order) > 8:
        yield f"\n  … and {len(order) - 8} more models"
    if order:
        yield "\n  Best measured here"
        yield from _suggestions(store, provider, order)
    yield "\n  /tune setup to choose step by step · /tune compare MODEL MODEL"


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
            s, t = json.loads(old["settings"]), json.loads(new["settings"])
            if any(s.get(k) != t.get(k) for k in keys):
                yield "  Not equal conditions · context or attempts were different."
        if old["version"] != new["version"]:
            yield "  Measured with different versions of PatchDawn."
        yield "  Solved by kind of work"
        for label, kinds in GOALS.values():
            (x, total), (y, _) = rates(old, kinds), rates(new, kinds)
            yield f"    {label} · A {x}/{total} · B {y}/{total}"
        only = [
            [n for n in a if x[n][0] == "pass" != y.get(n, [""])[0]]
            for x, y in ((a, b), (b, a))
        ]
        for letter, tasks in zip("AB", only, strict=True):
            if tasks:
                yield f"  Only {letter} solves · " + ", ".join(tasks)
        if evaluation.chance(*map(len, only)) >= 0.05:
            yield "  This difference can be chance. Measure both again to be sure."
        else:
            yield "  This difference is unlikely to be chance."
    else:
        yield "  Results cannot be compared until both have /eval run MODEL."
    if not session.profile.chat:
        yield from eval_cases.versus(store, provider, first, second)


def _pick(title, options):
    print("  " + title)
    for number, text in enumerate(options, 1):
        print(f"    [{number}] {text}")
    answer = view.ask("Choice [Enter to cancel] › ").strip()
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
        "What will you use it for the most?",
        [CHAT, *(label for label, _ in GOALS.values())],
    )
    if use is None:
        return
    wish = _pick(
        "What matters more?", ["Better results", "Quicker replies", "Save battery"]
    )
    if wish is None:
        return
    if use:
        rows = measured(store, provider)
        # Never load a model that this computer cannot hold just to measure it.
        waiting = [n for n in names if n not in rows and _fits(n, mac)]
        if waiting and not session.profile.chat:
            print(f"  Not measured yet · {', '.join(map(_name, waiting[:4]))}")
            for name in waiting[:4]:
                evaluation.command(session, "run " + name, yes)
        found = ranking(
            store, provider, names, goals[use - 1], "results" if not wish else "speed"
        )
        if not found:
            print("  No measurements, so there is nothing honest to recommend yet.")
            print("  /eval run MODEL measures one. /fit shows estimates by size.")
            return
        name, good, total, *_ = found[0]
        reason = f"solved {good} of {total} tasks of this kind here"
        if len(found) > 1 and close_call(
            store, provider, name, found[1][0], goals[use - 1]
        ):
            reason += f", close to {_name(found[1][0])}"
    else:
        quick = [(s[1] or 0, n) for n in names if (s := speed(store, provider, n))]
        if not quick:
            print("  No replies measured yet. Send a few messages and come back.")
            return
        rate, name = max(quick)
        reason = f"writes {rate:.0f} tokens/s here, the fastest measured"
        if not wish:
            print("  Conversation quality is not measured. Trust your own opinion.")
    print(f"\n  Suggested · {_name(name)}\n    Because it {reason}.")
    if Model(provider, name) == session.model:
        print("  You already use it.")
    elif yes(f"Use {_name(name)} now and remember it?"):
        session.model = Model(provider, name)
        remember_model(session.model)
        session.prompt_tokens = None
        print("  ✓ Local model saved ·", _name(name))
    if (
        wish == 2
        and not session.preferences.options["low_power"]
        and yes("Turn on low power, with less animation and one task at a time?")
    ):
        session.preferences.update({"low_power": True})
        print("  ✓ Low power on · /settings to turn it off")


def _fits(name, mac):
    entry = _entry(name)
    size = entry and (entry.mlx or entry.gguf)
    needed = model_fit.needed_mb(size) if size else evaluation.size_mb(name)
    return not (needed and mac) or model_fit.verdict(needed, mac.limit) != "too large"


def command(session, arg, yes):
    action, _, value = arg.partition(" ")
    if not arg:
        with view.working("Local models"):
            lines = "\n".join(panel(session)).split("\n")
        view.details(lines)
    elif arg == "setup":
        setup(session, yes)
    elif arg == "best":
        provider, names, problem = _installed(session)
        if problem:
            print("  " + problem)
        names = names or list(measured(session.store, provider))
        print("  Best measured here")
        print("\n".join(_suggestions(session.store, provider, names)))
    elif action == "compare" and len(value.split()) == 2:
        view.details(list(compare(session, *value.split())))
    else:
        raise ValueError(USAGE)
