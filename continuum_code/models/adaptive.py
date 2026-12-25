"""What was really seen of each model here, to choose one for a request.

Only two sources count: the tasks of /eval, which have a hidden check, and the
receipts of this project that ended as proved or failed. A model without either is
unknown, and unknown is not good or bad. Nothing is sent and no model is called.
"""

import json
import math
import re
from dataclasses import dataclass, replace

from continuum_code.core import outcome
from continuum_code.models import evaluation, performance, providers
from continuum_code.models.eval_tasks import TASKS
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean

# Loading another model takes time and memory, so a difference that can be chance is
# not a reason to do it. /tune uses the same limit.
CHANCE = 0.05
_RECENT = 200  # receipts
_FIX = re.compile(
    r"\b(?:corrig\w*|correg\w*|arregl\w*|fix\w*|bugs?|errore?s?|fall(?:a|o|os|an|ando)|"
    r"no (?:funciona|sirve|jala)|broken|wrong|fail\w*|doesn['’]?t work|debug\w*|depur\w*|"
    r"crash\w*|repar\w*)\b",
    re.IGNORECASE,
)
_HARD = re.compile(
    r"\b(?:refactor\w*|migra\w*|(?:varios|todos los|cada|several|all the|every|each|"
    r"multiple) (?:archivos?|files?|m[oó]dulos?|modules?)|todo el (?:proyecto|c[oó]digo)|"
    r"(?:whole|entire) (?:project|code\w*|app)|algoritmo|algorithm|parser?|"
    r"arquitectura|architecture|concurren\w*|dependenc\w*)\b",
    re.IGNORECASE,
)
_TALK = re.compile(
    r"^[¿¡\s]*(?:qu[eé]|c[oó]mo|cu[aá]l|por ?qu[eé]|explica\w*|expl[ií]came|dime|resume|"
    r"what|how|why|which|explain|tell me|summari[sz]e|hola|hi|hello|gracias|thanks)\b",
    re.IGNORECASE,
)
_CHANGE = re.compile(
    r"\b(?:cambi\w*|agreg\w*|a[nñ]ad\w*|cre[ae]\w*|haz\w*|pon\w*|escrib\w*|implement\w*|"
    r"change|add|create|make|write|build|update)\b",
    re.IGNORECASE,
)


def kind(task):
    """chat, change, fix or hard, from the words alone.

    The words do not show how difficult the work is. So the tasks of /eval are read
    with this same rule, and never with the labels that a person gave them.
    """
    names = {name.lower() for name in outcome.file_names(task)}
    if len(names) > 1 or len(task) > 600 or _HARD.search(task):
        return "hard"
    if _TALK.search(task) and not _CHANGE.search(task):
        return "chat"
    return "fix" if _FIX.search(task) else "change"


_KINDS = {task.name: kind(task.prompt) for task in TASKS}


@dataclass(frozen=True)
class Seen:
    """Results of one model with one kind of work, and with everything."""

    good: int = 0
    total: int = 0
    all_good: int = 0
    all_total: int = 0
    proved: int = 0
    failed: int = 0

    @property
    def rate(self):
        """Expected share of work that ends well, or None when nothing was seen.

        Few results of one kind lean on the results of the model as a whole, and
        those lean on one half. So 1 of 1 never beats 27 of 30.
        """
        good, total = self.everything
        if not total:
            return None
        whole = (good + 1) / (total + 2)
        good, total = self.alike
        return (good + 3 * whole) / (total + 3)

    @property
    def everything(self):
        return (
            self.all_good + self.proved,
            self.all_total + self.proved + self.failed,
        )

    @property
    def alike(self):
        return self.good + self.proved, self.total + self.proved + self.failed

    def why(self):
        parts = []
        if self.total:
            parts.append(
                t(
                    "{good} of {total} tasks like this in /eval",
                    good=self.good,
                    total=self.total,
                )
            )
        elif self.all_total:
            parts.append(
                t(
                    "{all_good} of {all_total} tasks in /eval",
                    all_good=self.all_good,
                    all_total=self.all_total,
                )
            )
        if self.proved or self.failed:
            parts.append(
                t(
                    "{proved} proved and {failed} failed in this project",
                    proved=self.proved,
                    failed=self.failed,
                )
            )
        return ", ".join(parts) or t("not measured here")


def seen(store, what):
    """Everything known about each (provider, model) for one kind of work."""
    found = {}
    for row in evaluation.latest(store):
        results = json.loads(row["results"])
        alike = [n for n in results if _KINDS.get(n) == what]
        good, total = sum(results[n][0] == "pass" for n in alike), len(alike)
        found[row["provider"], row["model"]] = [
            good, total, evaluation.passed(results), len(results), 0, 0,
        ]  # fmt: skip
    for row in store.db.execute(
        "SELECT body FROM receipts WHERE project=? ORDER BY id DESC LIMIT ?",
        (store.key, _RECENT),
    ):
        body = json.loads(row["body"])
        models = body["models"]
        if len(models) != 1 or body.get("kind") != what:
            continue  # Several models, or another kind of work, prove nothing here.
        if any(file["on_disk"] != "as written" for file in body["files"]):
            continue  # Something else touched the file. That is not the model.
        # Calls name a computer of the user "Node lab" and the router "node:lab".
        provider = re.sub(r"^Node ", "node:", models[0]["provider"])
        count = found.setdefault((provider, models[0]["model"]), [0, 0, 0, 0, 0, 0])
        if body["state"] == outcome.VERIFIED:
            count[4] += 1
        elif body["state"] in (outcome.FAILED, outcome.PARTIAL):
            count[5] += 1
    return {key: Seen(*count) for key, count in found.items()}


def by_chance(first, second):
    """Two-sided exact test for two (good, total) results. 1 when one is empty."""
    (a, n), (b, m) = first, second
    if not n or not m:
        return 1.0
    whole, ways = a + b, math.comb(n + m, a + b)
    chances = {
        i: math.comb(n, i) * math.comb(m, whole - i) / ways
        for i in range(max(0, whole - m), min(n, whole) + 1)
    }
    return min(1.0, sum(c for c in chances.values() if c <= chances[a] * (1 + 1e-9)))


def differ(first, second):
    """Tell whether two models really did differently, in this work or in all.

    Two looks at the results give chance two opportunities, so each counts double.
    """
    return bool(first and second) and CHANCE > 2 * min(
        by_chance(first.alike, second.alike),
        by_chance(first.everything, second.everything),
    )


def compare(items, known, current, required):
    """Leave a rate only where it is a reason to change the model in use.

    The model in memory is the reference. The rest count as equal to it unless their
    results differ by more than chance. Without a reference, every rate counts.
    """
    fit = [i for i in items if i.available and i.capacity >= required]
    ready = [i for i in fit if i.loaded] or [i for i in fit if i.model == current]
    if not ready:
        return items

    def results(item):
        return known.get((item.model.provider, item.model.name))

    base = next((i for i in ready if i.model == current), None) or max(
        ready, key=lambda i: (i.rate or 0, i.model.name)
    )
    return [
        item
        if item is base or differ(results(item), results(base))
        else replace(item, rate=base.rate)
        for item in items
    ]


def suggestion(session, task):
    """After a failure, another model that did clearly better on this kind of work."""
    what = kind(task)
    known = seen(session.store, what)
    current = known.get((session.model.provider, session.model.name))
    if what == "chat" or not current:
        return ""
    better = [
        (item.rate, name, item)
        for (provider, name), item in known.items()
        if provider == session.model.provider
        and item.rate > current.rate
        and differ(item, current)
    ]
    if not better:
        return ""
    try:
        here = providers.models(session.model.provider)
    except (OSError, ValueError):
        return ""
    machine = performance.machine()
    better = [
        row for row in better if row[1] in here and performance.fits(row[1], machine)
    ]
    if not better:
        return ""
    _, name, item = max(better, key=lambda row: (row[0], row[1]))
    return t(
        "{name} did better with work like this · {value} · this one, {value2} · /model changes it",
        name=clean(name),
        value=item.why(),
        value2=current.why(),
    )
