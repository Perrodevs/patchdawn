"""Keep transport counts out of model text and conversation summaries."""

from contextlib import contextmanager
from contextvars import ContextVar

ledger = ContextVar("usage", default=None)


@contextmanager
def capture():
    entries = []
    token = ledger.set(entries)
    try:
        yield entries
    finally:
        ledger.reset(token)


def record(result):
    entries = ledger.get()
    if entries is None:
        return
    info = result.get("usage") or {}
    if not isinstance(info, dict):
        info = {}
    details = info.get("prompt_tokens_details")
    cached = (
        details.get("cached_tokens")
        if isinstance(details, dict)
        else info.get("cache_read_input_tokens")
    )
    received = info.get(
        "prompt_tokens", info.get("input_tokens", result.get("prompt_eval_count"))
    )
    generated = info.get(
        "completion_tokens", info.get("output_tokens", result.get("eval_count"))
    )

    def count(n):
        return n if type(n) is int and 0 <= n < 10**10 else None

    received, generated, cached = map(count, (received, generated, cached))
    if received is not None and "input_tokens" in info:
        received += (cached or 0) + (
            count(info.get("cache_creation_input_tokens")) or 0
        )
    entries.append(
        [received, generated, cached, int(received is None or generated is None)]
    )


def save(session, entries):
    if not entries:
        return
    store = session.store
    if store.id is None:
        session.log("assistant", "Registro de uso de la sesión")
        session.save()
    with store.db:
        store.db.executemany(
            "INSERT INTO usage_log VALUES (?,?,?,?,?)",
            [(store.id, *e) for e in entries],
        )


def summary(store):
    received, generated, cached, partial = store.db.execute(
        "SELECT sum(received),sum(generated),sum(cached),sum(partial) FROM usage_log WHERE chat=?",
        (store.id,),
    ).fetchone()
    if received is None and generated is None:
        return "Tokens · sin datos reportados"
    note = " (parcial)" if partial else ""
    cache = f" · caché incluida {cached}" if cached is not None else ""
    return f"Tokens{note} · total {(received or 0) + (generated or 0)} · entrada {received or 0} · salida {generated or 0}{cache}"
