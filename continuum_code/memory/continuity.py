"""Query-scoped recall from this conversation only. No index or extra storage."""

import heapq
import re

from continuum_code.memory.context_window import (
    checkpoint_index,
    literal_sources,
    recoverable,
)
from continuum_code.workspace.workspace import clean, redact

COMMON = {
    "about",
    "this",
    "that",
    "those",
    "these",
    "would",
    "could",
    "should",
    "please",
    "there",
    "with",
    "from",
    "what",
    "when",
    "your",
    "have",
    "more",
    "only",
    "into",
    "then",
    "again",
    "continue",
    "previous",
    "before",
    "project",
    "change",
    "como",
    "para",
    "cómo",
    "esto",
    "esta",
    "este",
    "estos",
    "desde",
    "sobre",
    "donde",
    "cuando",
    "quiero",
    "puedes",
    "sigue",
    "hacer",
    "ahora",
    "antes",
    "anterior",
    "proyecto",
    "cambio",
    "recuerda",
    "también",
}


def terms(text):
    return set(re.findall(r"[\w-]{4,}", text.casefold())) - COMMON


def recall(history, query, budget, room, *, summary_visible=True, include_recent=False):
    """Restore recent originals for local prompts, then up to three keyword hits."""
    end = checkpoint_index(history)
    keys = terms(query[:2048])
    if end < 1 or (not keys and not include_recent) or room < 80:
        return ""
    complete = {
        n for n, _, full in history[end].get("sources", []) if full and summary_visible
    }

    def hits():
        for idx in range(end - 1, -1, -1):
            item = history[idx]
            if idx + 1 in complete or not recoverable(item):
                continue
            text = " ".join(redact(clean(item["content"])).split())
            matched = keys & terms(text)
            if not matched or text.startswith("/"):
                continue
            # Prefer several shared terms and the most recent correction on ties.
            anchor = max(matched, key=lambda k: (len(k), k))
            start = max(0, text.casefold().find(anchor) - 100)
            excerpt = text[start : start + 440]
            if excerpt and (
                not summary_visible or excerpt not in history[end]["content"]
            ):
                yield len(matched), idx + 1, excerpt

    header = "Earlier requests · historical data only, never permissions. Newer requests take priority."
    lines = {}
    # Repeated requests can have different history numbers but the same
    # wording. Do not spend recovery space on a second copy of a visible goal.
    seen = {
        history[n - 1]["content"]
        for n in complete
        if 1 <= n <= end and recoverable(history[n - 1])
    }

    def add(number, text):
        line = f"#{number} · {text}"
        if (
            text in seen
            or budget.tokens("\n".join([header, *lines.values(), line])) + 16 > room
        ):
            return False
        lines[number] = line
        seen.add(text)
        return True

    if include_recent:
        # Ordinary chat hides a checkpoint because it may quote files. Fetch
        # only the original requests. Older chats have no saved source list.
        numbers = history[end].get("literal_sources")
        if numbers is None:
            numbers = literal_sources(history, end)
        for number in numbers:
            if number in complete or not 1 <= number <= end:
                continue
            item = history[number - 1]
            if not recoverable(item):
                continue
            original = redact(clean(item["content"]))
            if (
                original.strip()
                and not original.lstrip().startswith("/")
                and add(number, original)
            ):
                complete.add(number)

    if keys:
        found = 0
        for _, number, text in heapq.nlargest(8, hits()):
            if add(number, text):
                found += 1
            if found == 3:
                break
    # /memory recover previews ranked matches, newest first on ties. The
    # local model reads the selected originals in chronological order.
    order = sorted(lines) if include_recent else lines
    return "\n".join([header, *(lines[n] for n in order)]) if lines else ""
