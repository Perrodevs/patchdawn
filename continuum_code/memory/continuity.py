"""Query-scoped recall from this conversation only. No index or extra storage."""

import heapq
import re

from continuum_code.memory.context_window import checkpoint_index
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


def recall(history, query, budget, room, *, summary_visible=True):
    """Find up to three omitted requests. Never replay commands or tool output."""
    end = checkpoint_index(history)
    keys = terms(query[:2048])
    if end < 1 or not keys or room < 80:
        return ""
    complete = {
        n for n, _, full in history[end].get("sources", []) if full and summary_visible
    }

    def hits():
        for idx in range(end - 1, -1, -1):
            item = history[idx]
            if (
                idx + 1 in complete
                or item.get("role") != "user"
                or item.get("kind") not in ("request", "goal_request")
                or any(
                    item.get(k)
                    for k in ("excluded", "checkpoint", "pinned", "skip_recovery")
                )
            ):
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
    lines = []
    seen = set()
    for _, number, text in heapq.nlargest(8, hits()):
        line = f"#{number} · {text}"
        if text in seen or budget.tokens("\n".join([header, *lines, line])) + 16 > room:
            continue
        lines.append(line)
        seen.add(text)
        if len(lines) == 3:
            break
    return "\n".join([header, *lines]) if lines else ""
