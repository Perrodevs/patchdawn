"""Project routing policy. Discovery never contacts external servers implicitly."""

import os
import time
from contextlib import contextmanager

from continuum_code.core.onboarding import preferred_model
from continuum_code.integrations.nodes import node_registry
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.terminal import console_view
from continuum_code.workspace.workspace import clean, has_secret

MODES = ("manual", "auto", "local-only", "economy")
ACTIONS = (*MODES, "prefer", "clear", "preview")


def policy(session):
    db = session.store.db
    db.execute(
        "CREATE TABLE IF NOT EXISTS model_policy(project TEXT PRIMARY KEY,mode TEXT NOT NULL)"
    )
    row = db.execute(
        "SELECT mode FROM model_policy WHERE project=?", (session.store.key,)
    ).fetchone()
    if not row:
        return "manual"
    if row[0] not in MODES:
        # Preserve access to /router manual even with invalid stored data.
        return "local-only"
    return row[0]


def require_external(session):
    if policy(session) == "local-only":
        raise ValueError("External inference blocked by /router local-only.")


def command(session, arg):
    action, _, rest = arg.partition(" ")
    if action == "preview" and rest.strip():
        mode = policy(session)
        if mode == "manual":
            print("  Manual ·", session.model.provider, clean(session.model))
        else:
            select(session, rest, mode)
        return
    if rest:
        raise ValueError("Use /router preview TASK.")
    if action in MODES:
        policy(session)
        db = session.store.db
        with db:
            db.execute(
                "INSERT OR REPLACE INTO model_policy VALUES(?,?)",
                (session.store.key, action),
            )
        if action == "local-only":
            session.connected.clear()
            session.route_preference = None
            if session.model.provider not in providers.LOCAL:
                session.model = preferred_model()
                session.prompt_tokens = None
    elif action == "prefer":
        session.route_preference = session.model
    elif action == "clear":
        session.route_preference = None
    elif action:
        raise ValueError("Use /router manual, auto, local-only or economy.")
    print("  Routing ·", policy(session), "· project setting")
    pref = getattr(session, "route_preference", None)
    if pref:
        print("  Preferred this chat ·", pref.provider, clean(pref))
    print("  /router manual | auto | economy | local-only · /router preview TASK")
    print("  /router prefer · favor current model this chat · /router clear")


def candidates(session, mode):
    from continuum_code.models.model_rank import Candidate

    # Cap local metadata requests even for an enormous model catalog.
    for provider in providers.LOCAL:
        start = time.monotonic()
        try:
            names = providers.models(provider)
        except (OSError, ValueError):
            continue
        elapsed = time.monotonic() - start
        priority = getattr(session, "route_preference", None)
        for name in sorted(
            names,
            key=lambda x: (
                providers.Model(provider, x) != priority,
                providers.Model(provider, x) != session.model,
            ),
        )[:4]:
            if has_secret(name):
                continue
            model = providers.Model(provider, name)
            yield Candidate(
                model, Budget.for_model(model).capacity, latency=elapsed, cost=0
            )
    if mode == "local-only":
        return
    for node, names, latency in session.connected.copy().values():
        try:
            if node_registry.get(session.store.db, node.name) != node:
                continue
        except ValueError:
            continue
        if node.key and not os.getenv(node.key):
            continue
        for name in names:
            if not has_secret(name):
                model = providers.Model("node:" + node.name, name, node)
                yield Candidate(
                    model,
                    Budget.for_model(model).capacity,
                    latency=latency,
                    reasoning=node.reasoning,
                    tools=node.tools,
                    ram=node.ram,
                    cost=node.cost,
                )


def select(session, task, mode):
    from continuum_code.models.model_rank import choose

    # Use a conservative lower bound. The provider checks the final messages,
    # including condensed history and excerpts, against the actual budget.
    required = len(task.encode()) + len(providers.system_message("").encode()) + 24
    with console_view.working("Local model inventory"):
        ranked = choose(
            list(candidates(session, mode)),
            task,
            required,
            mode,
            getattr(session, "route_preference", None),
        )
    model = ranked.model
    print(
        f"  Router · {mode} · {model.provider} · {clean(model)} · {ranked.capacity} input budget"
    )
    return model


@contextmanager
def routed(session, task, repair):
    mode = policy(session)
    original = session.model
    if mode == "manual" or repair:
        if original.provider not in providers.LOCAL:
            require_external(session)
        try:
            yield
        except ValueError:
            if original.node:
                session.connected.pop(original.node.name, None)
            raise
        return
    selection = select(session, task, mode)
    session.model = selection
    previous = session.prompt_tokens
    if selection != original:
        session.prompt_tokens = None
    try:
        yield
    except ValueError:
        if selection.node:
            session.connected.pop(selection.node.name, None)
        raise
    finally:
        # An explicit denial returns the session to its safe local default.
        if session.model == selection and selection != original:
            session.model = original
            session.prompt_tokens = previous
