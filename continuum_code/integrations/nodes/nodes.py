"""Explicit, session-only connections to registered inference servers."""

import time

from continuum_code.core.onboarding import preferred_model
from continuum_code.integrations.nodes import node_registry as registry
from continuum_code.memory import observations
from continuum_code.models import providers
from continuum_code.terminal import console_view as view
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact

ACTIONS = ("add", "connect", "status", "models", "benchmark", "remove", "help")
HELP = """  /nodes add NAME URL [key=CONTINUUM_NODE_KEY timeout=90 stream=on tools=off]
    Optional profile · context=8192 reasoning=off ram=MB cost=USD_PER_MILLION
  /nodes connect NAME [MODEL] · select for this session
  /nodes status NAME · /nodes models NAME · /nodes benchmark NAME [MODEL]
  /nodes remove NAME · forget registration, preserve chats"""


def providers_list(db):
    return ["node:" + name for name in registry.nodes(db)]


def check_selection(session):
    node = getattr(session.model, "node", None)
    if node and registry.get(session.store.db, node.name) != node:
        raise ValueError("Registration changed. Connect again with /nodes.")


def describe(node):
    print(
        t("  Node ·"),
        node.name,
        node.url,
        "·",
        t("bearer") if node.key else t("anonymous"),
    )
    if node.url.startswith("http:"):
        print(t("  Warning · plaintext HTTP. Use a trusted tunnel for remote hosts."))


def close(node=None):
    from continuum_code.integrations.nodes import node_transport

    node_transport.close(node)


def _pick(names, model):
    if not names:
        raise ValueError("No eligible chat models are available.")
    if model:
        if model not in names:
            raise ValueError("Model unavailable. Check /nodes models.")
        return model
    if len(names) == 1:
        return names[0]
    for i, name in enumerate(names, 1):
        print(f"  {i}  {clean(name)}")
    pick = view.ask(t("Model [Enter to cancel] › ")).strip()
    if not pick:
        return None
    if not pick.isdecimal() or not 1 <= int(pick) <= len(names):
        raise ValueError("Choose a listed model.")
    return names[int(pick) - 1]


def benchmark(model):
    """One constant prompt. Exclude discovery from the end-to-end measurement."""
    start = time.monotonic()
    reply = providers.ask(
        model,
        [
            {
                "role": "user",
                "content": 'Return JSON with exactly one field "reply" containing "OK".',
            }
        ],
        review_only=True,
        output_limit=256,
        approved_destination=model.node,
    )
    elapsed = time.monotonic() - start
    if reply["reply"].strip().upper() != "OK":
        raise ValueError("Benchmark failed · expected OK.")
    print(
        t(
            "  Benchmark · {model} · {elapsed:.3f} s · verified reply",
            model=clean(model),
            elapsed=elapsed,
        )
    )


def command(session, arg, yes):
    db = session.store.db
    action, _, rest = arg.partition(" ")
    rest = rest.strip()
    if not action or action == "help":
        if not action:
            for n in registry.nodes(db).values():
                print(
                    "  ",
                    n.name,
                    n.url,
                    "·",
                    t("selected")
                    if getattr(session.model, "node", None) == n
                    else t("registered"),
                )
        print(t(HELP))
        return
    if action == "add":
        node = registry.parse(rest)
        describe(node)
        registry.register(db, node)
        print(t("  Registered · no connection made."))
        return
    name, _, model = rest.partition(" ")
    model = model.strip()
    if model and not providers.usable_model(model):
        raise ValueError("Unsupported node model.")
    if (
        action not in ACTIONS
        or not name
        or (model and action not in ("connect", "benchmark"))
    ):
        raise ValueError(HELP)
    if action == "remove":
        if yes(t("Forget node {value}?", value=redact(clean(name)))):
            try:
                observations.forget(registry.get(db, name))
            except ValueError:
                pass  # A corrupt registration must remain removable.
            registry.remove(db, name)
            close()
            session.connected = {
                k: v for k, v in session.connected.items() if k.lower() != name.lower()
            }
            if session.model.node and session.model.node.name.lower() == name.lower():
                session.model = preferred_model()
                session.prompt_tokens = None
            print(t("  Registration removed."))
        return
    from continuum_code.models import model_router

    model_router.require_external(session)
    node = registry.get(db, name)
    describe(node)
    if not yes(t("Request the model list from this address?")):
        return
    from continuum_code.integrations.nodes import node_transport

    start = time.monotonic()
    previous = session.connected.pop(node.name, None)
    try:
        with view.working(t("Node discovery")):
            names = [
                name
                for name in node_transport.models(node)
                if providers.usable_model(name)
            ]
    except (OSError, ValueError):
        observations.catalog("node:" + node.name, None, time.monotonic() - start, node)
        raise
    latency = time.monotonic() - start
    observations.catalog("node:" + node.name, names, latency, node)
    if previous and previous[0] == node:
        session.connected[node.name] = (node, tuple(names), latency)
    print(
        t(
            "  Online · {names} eligible models · {value:.0f} ms",
            names=len(names),
            value=latency * 1000,
        )
    )
    if action == "models":
        for item in names:
            print("  ", clean(item))
    if action not in ("connect", "benchmark"):
        return
    selected = _pick(names, model)
    if not selected:
        return
    target = providers.Model("node:" + node.name, selected, node)
    if action == "benchmark":
        if yes(
            t(
                "Send a fixed OK prompt to {selected} without project data?",
                selected=clean(selected),
            )
        ):
            benchmark(target)
        return
    session.connected[node.name] = (node, tuple(names), latency)
    session.model = target
    session.prompt_tokens = None
    print(t("  Selected ·"), clean(selected), t("· approval required for each prompt."))
