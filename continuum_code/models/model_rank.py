"""Deterministic selection from an already collected catalog. No discovery or I/O."""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

from continuum_code.models import providers


@dataclass(frozen=True)
class Candidate:
    """Input capacity in tokens, catalog latency in seconds, USD/M tokens, free MB."""

    model: providers.Model
    capacity: int
    latency: float | None = None
    reasoning: bool = False
    tools: bool = False
    cost: float | None = None
    ram: int | None = None
    available: bool = True
    rate: float | None = None  # share of similar work that ended well here
    loaded: bool | None = None  # None when the server does not say
    why: str = ""


_REASONING = re.compile(
    r"\b(?:reason\w*|razona\w*|analy[sz]\w*|an[aá]li\w*|debug\w*|depur\w*|"
    r"architect\w*|arquitect\w*|refactor\w*|diseñ\w*|design\w*|"
    r"complex\w*|complej\w*|optimi\w*|plan\w*|audit\w*|diagn\w*|"
    r"step by step|paso a paso|root cause|causa ra[ií]z)\b",
    re.IGNORECASE,
)
_TOOLS = re.compile(
    r"\b(?:tools?|herramientas?|run|execute|ejecut\w*|corre|test\w*|pruebas?|"
    r"edit\w*|modif\w*|implement\w*|fix|corrig\w*|arregl\w*|"
    r"busca\w*|search|inspect\w*|inspeccion\w*|files?|archivos?|git|terminal)\b",
    re.IGNORECASE,
)


def _known(value):
    return value is not None and math.isfinite(value) and value >= 0


def choose(
    candidates: Iterable[Candidate],
    task: str,
    required: int,
    mode: str,
    preferred: providers.Model | None = None,
) -> Candidate:
    """Economy minimizes known cost first. Other modes prioritize task fit."""
    if mode not in ("auto", "local-only", "economy"):
        raise ValueError("Unknown model selection mode.")
    if required < 0:
        raise ValueError("Required input cannot be negative.")
    complex_task = required >= 8192 or len(task) >= 1000 or _REASONING.search(task)
    needs_tools = _TOOLS.search(task)

    def rank(item):
        local = item.model.provider in providers.LOCAL
        cost = 0 if local else item.cost
        if not _known(cost):
            cost = math.inf
        # Each requested capability outweighs the combined secondary bonuses.
        score = 6 * int(bool(complex_task and item.reasoning))
        score += 6 * int(bool(needs_tools and item.tools))
        # The choice of the person weighs more than a model being in memory.
        score += 2 * (item.model == preferred)
        score += 1 / (1 + cost)
        if _known(item.latency):
            score += 1 / (1 + item.latency)
        if _known(item.ram):
            score += item.ram / (4096 + item.ram)
        # What was seen of each model here. An unknown one counts as one half.
        score += 10 * (0.5 if item.rate is None else item.rate)
        score += bool(item.loaded)
        # Additional headroom matters most when close to the input limit.
        score += 1 - required / item.capacity
        return (
            cost if mode == "economy" else 0,
            -score,
            not local,
            item.model.provider,
            item.model.name,
        )

    eligible = (
        item
        for item in candidates
        if item.available
        and item.capacity > 0
        and item.capacity >= required
        and (mode != "local-only" or item.model.provider in providers.LOCAL)
    )
    result = min(eligible, key=rank, default=None)
    if result is None:
        raise ValueError("No available model fits this mode and input size.")
    return result
