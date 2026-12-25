"""Project routing policy. Discovery never contacts external servers implicitly."""

import os
import time
from contextlib import contextmanager

from continuum_code.core.onboarding import preferred_model
from continuum_code.integrations.nodes import node_registry
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.terminal import console_view
from continuum_code.terminal.language import t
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
            print(t("  Manual ·"), session.model.provider, clean(session.model))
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
    print(t("  Routing ·"), policy(session), t("· project setting"))
    pref = getattr(session, "route_preference", None)
    if pref:
        print(t("  Preferred this chat ·"), pref.provider, clean(pref))
    print(t("  /router manual | auto | economy | local-only · /router preview TASK"))
    print(t("  /router prefer · favor current model this chat · /router clear"))


def candidates(session, mode, known=None):
    from continuum_code.models import performance
    from continuum_code.models.model_rank import Candidate

    known = known or {}
    machine = performance.machine()

    def result(model):
        found = known.get((model.provider, model.name))
        return {"rate": found and found.rate, "why": found.why() if found else ""}

    # Cap local metadata requests even for an enormous model catalog.
    for provider in providers.LOCAL:
        start = time.monotonic()
        try:
            names = providers.models(provider)
        except (OSError, ValueError):
            continue
        elapsed = time.monotonic() - start
        priority = getattr(session, "route_preference", None)
        first = sorted(
            names,
            key=lambda x: (
                providers.Model(provider, x) != priority,
                providers.Model(provider, x) != session.model,
                (provider, x) not in known,
            ),
        )[:4]
        budgets = {
            model: Budget.for_model(model)
            for name in first
            if not has_secret(name)
            for model in [providers.Model(provider, name)]
        }
        # Only LM Studio says which of its models are in memory. When it names none,
        # it may also be an older server that does not answer that question.
        says = provider == "LM Studio" and any(b.detected for b in budgets.values())
        for model, budget in budgets.items():
            yield Candidate(
                model,
                budget.capacity,
                latency=elapsed,
                cost=0,
                loaded=budget.detected if says else None,
                # The size is an estimate. It never rules out a model already in use.
                available=model == session.model
                or (says and budget.detected)
                or performance.fits(model.name, machine),
                **result(model),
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
                    **result(model),
                )


def select(session, task, mode):
    from continuum_code.models import adaptive
    from continuum_code.models.model_rank import choose

    known = adaptive.seen(session.store, adaptive.kind(task))
    # Use a conservative lower bound. The provider checks the final messages,
    # including condensed history and excerpts, against the actual budget.
    required = len(task.encode()) + len(providers.system_message("").encode()) + 24
    with console_view.working(t("Local model inventory")):
        ranked = choose(
            adaptive.compare(
                list(candidates(session, mode, known)), known, session.model, required
            ),
            task,
            required,
            mode,
            getattr(session, "route_preference", None),
        )
    model = ranked.model
    print(
        t(
            "  Router · {mode} · {provider} · {model} · {capacity} input budget",
            mode=mode,
            provider=model.provider,
            model=clean(model),
            capacity=ranked.capacity,
        )
    )
    reasons = [ranked.why or t("not measured here · /eval run measures it")]
    if ranked.loaded is not None:
        reasons.append(
            t("already loaded") if ranked.loaded else t("it has to load first")
        )
    print(t("  Why · ") + " · ".join(reasons))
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
