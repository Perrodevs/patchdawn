"""Bounded, process-local observations from requests the user already initiated."""

import hashlib
import threading
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from time import monotonic, time

from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, has_secret


@dataclass(slots=True)
class _Stats:
    discovered: float | None = None
    latency: float = 0
    count: int | None = None
    names: tuple[str, ...] = ()
    active: int = 0
    succeeded: int = 0
    failed: int = 0
    cancelled: int = 0
    finished: float | None = None
    outcome: str = ""
    elapsed: float = 0
    speed: float | None = None


_LIMIT = 128
_timings = deque(maxlen=500)
_lock = threading.Lock()
_stats = {}
_active = 0
_writing = 0
_MISSING = object()
_latest = (None, None)


def latest():
    """Most recent generated token count and writing rate, without model text."""
    with _lock:
        return _latest


def _key(provider, node):
    # Hash both parts. An alias can be reused for an entirely different server.
    identity = f"node:{node.name.casefold()}\0{node.url}" if node else provider
    return hashlib.sha256(identity.encode()).digest()


def _entry(key):
    """Called with the lock held. Prefer evicting the oldest idle entry."""
    if key not in _stats:
        if len(_stats) >= _LIMIT:
            for old, stats in _stats.items():
                if not stats.active:
                    del _stats[old]
                    break
            else:
                return _Stats()  # Still counted in the process-wide active total.
        _stats[key] = _Stats()
    return _stats[key]


def active() -> int:
    with _lock:
        return _active


def writing() -> int:
    """Requests that already receive words. The rest still read the prompt."""
    with _lock:
        return _writing


@contextmanager
def writer():
    """Count one request as writing from begin() until its reply ends."""
    begun = False

    def begin():
        nonlocal begun
        global _writing
        with _lock:
            _writing += not begun
            begun = True

    try:
        yield begin
    finally:
        global _writing
        with _lock:
            _writing -= begun


def forget(node):
    with _lock:
        _stats.pop(_key("", node), None)


def _tokens(result):
    usage = result.get("usage")
    if isinstance(usage, dict):
        return usage.get("completion_tokens", usage.get("output_tokens"))
    return result.get("eval_count")


def timing(provider, model, result, reading, total):
    """Note how long one local reply took. No text is kept."""
    if reading is None or not isinstance(result, dict) or "error" in result:
        return
    tokens = _tokens(result)
    usage = result.get("usage")
    details = usage.get("completion_tokens_details") if isinstance(usage, dict) else 0
    if isinstance(details, dict):
        # Hidden reasoning is written before the first visible word.
        thinking = details.get("reasoning_tokens")
        if type(tokens) is int and type(thinking) is int:
            tokens -= thinking
    writing = total - reading
    if type(tokens) is not int or tokens < 20 or writing < 0.1:
        writing = tokens = None
    global _latest
    with _lock:
        _latest = (_tokens(result), tokens / writing if writing else None)
        _timings.append((time(), provider, model, max(0, reading), writing, tokens))


def take():
    """Hand over the noted times once."""
    with _lock:
        rows = list(_timings)
        _timings.clear()
    return rows


@contextmanager
def request(model):
    """Finish on record(), even if a fleet batch keeps its other contexts open."""
    global _active
    key = _key(model.provider, model.node)
    start = monotonic()
    with _lock:
        stats = _entry(key)
        stats.active += 1
        _active += 1

    done = False

    def finish(outcome, tokens=None):
        nonlocal done
        global _active
        with _lock:
            if done:
                return
            done = True
            _active -= 1
            stats.active -= 1
            stats.finished = monotonic()
            stats.elapsed = stats.finished - start
            stats.outcome = outcome
            setattr(stats, outcome, getattr(stats, outcome) + 1)
            stats.speed = None
            if type(tokens) is int and 0 <= tokens < 10**10 and stats.elapsed > 0:
                stats.speed = tokens / stats.elapsed

    def record(result, generated=_MISSING):
        if not isinstance(result, dict) or "error" in result:
            finish("failed")
        else:
            finish("succeeded", _tokens(result) if generated is _MISSING else generated)

    try:
        yield record
    except Exception:
        finish("failed")
        raise
    finally:
        # Ctrl-C, closing a generator or abandoning a pending worker.
        finish("cancelled")


def catalog(provider: str, names: list[str] | None, latency: float, node=None):
    """Keep only a small, printable sample of eligible model IDs."""
    sample = tuple(
        clean(name) if len(name) <= 80 else clean(name[:79]) + "…"
        for name in (names or [])[:8]
        if isinstance(name, str)
        and 0 < len(name) <= 256
        and name.isprintable()
        and "://" not in name
        and not has_secret(name)
    )
    with _lock:
        stats = _entry(_key(provider, node))
        stats.discovered = monotonic()
        stats.latency = latency
        stats.count = len(names) if names is not None else None
        stats.names = sample


def lines(provider: str, node=None) -> list[str]:
    """Snapshot only. A past response is no guarantee of current availability."""
    with _lock:
        stats = _stats.get(_key(provider, node), _Stats())
        now = monotonic()
        catalog_status = t("Discovery · unknown")
        if stats.discovered is not None:
            status = "failed"
            if stats.count is not None:
                unit = "model" if stats.count == 1 else "models"
                status = f"succeeded · {stats.count} {unit}"
            catalog_status = t(
                "Discovery · {status} · {value:.0f} ms · {value2:.0f}s ago",
                status=said(status),
                value=stats.latency * 1000,
                value2=now - stats.discovered,
            )
        result = [catalog_status]
        if stats.names:
            suffix = " · …" if len(stats.names) < stats.count else ""
            result.append(t("Models · ") + ", ".join(stats.names) + suffix)
        result.append(
            t(
                "Inference · {active} active · {succeeded} succeeded · {failed} failed · {cancelled} cancelled",
                active=stats.active,
                succeeded=stats.succeeded,
                failed=stats.failed,
                cancelled=stats.cancelled,
            )
        )
        if stats.finished is not None:
            rate = t("unknown") if stats.speed is None else f"{stats.speed:.1f}"
            result.append(
                t(
                    "Last · {outcome} · {value:.0f}s ago · {elapsed:.3f} s · {rate} tokens/s end-to-end",
                    outcome=stats.outcome,
                    value=now - stats.finished,
                    elapsed=stats.elapsed,
                    rate=rate,
                )
            )
        return result
