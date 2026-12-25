"""Bounded in-memory command telemetry. Never record command arguments or tool output."""

import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from continuum_code.terminal.language import said, t

active = ContextVar("command_trace", default=None)


@dataclass
class Trace:
    action: str
    started: float = field(default_factory=time.perf_counter)
    events: list = field(default_factory=list)
    role: str = ""
    result: str = "returned"
    seconds: float = 0

    def add(self, label):
        self.events.append(label)
        del self.events[:-20]


@contextmanager
def track(session, action):
    trace = Trace(action)
    token = active.set(trace)
    try:
        yield
    except (KeyboardInterrupt, EOFError, PermissionError):
        trace.result = "cancelled"
        raise
    except Exception as exc:
        trace.result = "stopped · " + type(exc).__name__
        raise
    finally:
        active.reset(token)
        trace.seconds = time.perf_counter() - trace.started
        if action not in ("/activity", "/status", "/resources", "/help") and (
            action != "/settings" or trace.events
        ):
            session.recent.append(trace)


def note(label):
    if trace := active.get():
        trace.add(label)


def role(label):
    if trace := active.get():
        trace.role = label
        trace.add(label)


def current_role():
    trace = active.get()
    return trace.role if trace else ""


def recovery(session):
    pending = len(session.pending())
    reversible = session.store.db.execute(
        "SELECT count(*) FROM changes WHERE project=? AND state='applied'",
        (session.store.key,),
    ).fetchone()[0]
    print(
        t(
            "  {pending} proposed · /diff · {reversible} reversible in project · /backups · /undo",
            pending=pending,
            reversible=reversible,
        )
    )
    if session.store.unfinished():
        print(t("  Unfinished work · /tasks · /continue ID · /cancel ID"))
    if session.store.last_batch():
        print(t("  Latest batch · /batch undo"))
    if pending:
        print(t("  Inspect /diff before /test, /apply or /discard."))


def show(session):
    from continuum_code.core.task_resources import describe

    print(t("  Activity · current project in this process · newest first"))
    if not session.recent:
        print(t("  No previous actions."))
    for trace in reversed(session.recent):
        print(f"  {trace.action} · {said(trace.result)} · {trace.seconds:.2f} s")
        if trace.events:
            print("    " + " → ".join(map(said, trace.events)))
    recovery(session)
    describe(session)
    print(t("  /team last · /agents last · /doctor for connection errors"))
