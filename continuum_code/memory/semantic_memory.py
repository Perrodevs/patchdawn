"""Explicit, local similarity previews. Never change the automatic context."""

import math

from continuum_code.core import task_resources
from continuum_code.integrations.nodes import node_transport
from continuum_code.memory.project_memory import norm
from continuum_code.terminal import console_view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import has_credential, has_secret

MODEL = "text-embedding-nomic-embed-text-v1.5"
MAX_TOPICS = 24


def similarities(result, count):
    """Use the returned indexes, never the order of the response array."""
    if not isinstance(result, dict) or result.get("model") != MODEL:
        raise ValueError
    data = result.get("data")
    if not isinstance(data, list) or len(data) != count:
        raise ValueError
    vectors = {}
    width = None
    for item in data:
        if not isinstance(item, dict):
            raise TypeError
        index, v = item.get("index"), item.get("embedding")
        if (
            type(index) is not int
            or index in vectors
            or not 0 <= index < count
            or not isinstance(v, list)
            or not 1 <= len(v) <= 4096
            or (width is not None and len(v) != width)
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in v)
        ):
            raise ValueError
        width = len(v)
        length = math.hypot(*v)
        if not length or not math.isfinite(length):
            raise ValueError
        vectors[index] = [x / length for x in v]
    return [
        math.fsum(a * b for a, b in zip(vectors[0], vectors[i]))
        for i in range(1, count)
    ]


def preview(groups, question, approve, show):
    if not question.isprintable() or len(question) > 500 or has_secret(question):
        raise ValueError("Use a short question without credentials.")
    topics = [
        name
        for name, rows in groups.items()
        if not has_secret(name)
        and not has_credential(name, normalize=norm)
        and name.isprintable()
        and not any(has_secret(r["topic"]) or has_secret(r["choice"]) for r in rows)
    ]
    if not topics:
        print(t("  No eligible project decisions."))
        return
    if len(topics) > MAX_TOPICS:
        print(
            t(
                "  Comparing the {max_topics} most recently recorded topics of {topics}.",
                max_topics=MAX_TOPICS,
                topics=len(topics),
            )
        )
        topics = topics[:MAX_TOPICS]
    print(t("  LM Studio · http://127.0.0.1:1234/v1/embeddings · {model}", model=MODEL))
    print(t("  Question ·"), question)
    print(t("  Topics ·"), ", ".join(topics))
    if not approve or not approve(
        t("Send this question and these topic names once to local LM Studio?")
    ):
        print(t("  Cancelled. Nothing sent."))
        return
    task_resources.reserve(1, 0)
    texts = ["search_query: " + question] + [
        "search_document: " + name for name in topics
    ]
    try:
        with console_view.working(t("Local memory search")):
            result = node_transport.local_embeddings(MODEL, texts)
        scores = similarities(result, len(texts))
    except (ValueError, OverflowError, TypeError):
        raise ValueError(
            "Local search failed. Check the LM Studio embedding model or use /memory recall."
        ) from None
    print(t("  Similarity suggestions only · no automatic changes to context"))
    for score, name in sorted(zip(scores, topics), reverse=True)[:3]:
        rows = groups[name]
        if len(rows) > 1:
            print(t("  Conflicting decisions · /memory conflicts"))
        show([dict(r, reason=f"similarity {score:.3f}") for r in rows])
