"""Per-command inference limits and local task selection. No permission grants."""

import resource
import sys
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

ROLES = ("team", "agents", "parallel")
current = ContextVar("resources", default=None)


def peak_mb():
    scale = 1024**2 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale


@dataclass
class Meter:
    calls: int
    output: int
    seconds: int
    memory: int
    used: int = 0
    started: float | None = None
    elapsed: float = 0

    def check(self, count):
        if self.used + count > self.calls:
            raise ValueError("Model call limit reached. Check /resources and /tasks.")
        if self.memory and peak_mb() >= self.memory:
            raise ValueError("CLI memory budget reached. Restart or check /resources.")
        self.timeout(120)

    def reserve(self, count, requested):
        self.check(count)
        if self.started is None:
            self.started = time.monotonic()
        self.used += count
        return min(self.output, requested)

    def worker_slot(self):
        """Grant one already reserved request to an independent spawned worker."""
        return Meter(1, self.output, self.seconds, self.memory, started=self.started)

    def timeout(self, default):
        if not self.seconds or self.started is None:
            return default
        left = self.seconds - (time.monotonic() - self.started)
        if left <= 0:
            raise ValueError(
                "Inference time budget reached. Check /resources and /tasks."
            )
        return min(left, default)


def preflight(count):
    """Decline a known multi-role plan before asking permission for a partial run."""
    if meter := current.get():
        meter.check(count)


def reserve(count, requested):
    meter = current.get()
    return meter.reserve(count, requested) if meter else requested


def timeout(default):
    meter = current.get()
    return meter.timeout(default) if meter else default


@contextmanager
def measure(session):
    options = session.preferences.options
    meter = Meter(
        *(
            options[key]
            for key in ("model_calls", "output_cap", "model_seconds", "client_mb")
        )
    )
    token = current.set(meter)
    try:
        yield meter
    finally:
        current.reset(token)
        if meter.started is not None:
            meter.elapsed = time.monotonic() - meter.started
            session.last_meter = meter


def describe(session):
    p = session.preferences.options
    print(
        f"  Per command · {p['model_calls']} model calls · up to {p['output_cap']} output tokens each"
    )
    window = f"{p['model_seconds']} s" if p["model_seconds"] else "off"
    peak = f"{p['client_mb']} MiB" if p["client_mb"] else "off"
    print(f"  Inference window · {window} · CLI peak budget · {peak}")
    print(f"  CLI peak · {peak_mb():.1f} MiB · excludes model servers and workers")
    meter = session.last_meter
    if meter:
        print(
            f"  Last inference window · {meter.used}/{meter.calls} calls reserved · {meter.elapsed:.2f} s through command end"
        )
    print("  Adjust limits in /settings Agent. Server limits may be lower.")


def configure(session, arg, pick):
    from console_view import ask
    from providers import LOCAL, usable_model
    from review import check_sensitive
    from workspace import clean

    if arg:
        role, _, value = arg.partition(" ")
        if role not in ROLES or value not in ("", "reset"):
            raise ValueError("Use /route team|agents|parallel [reset].")
        if value:
            session.routes.pop(role, None)
        else:
            providers = list(LOCAL)
            for i, provider in enumerate(providers, 1):
                print(f"  {i}  {provider}")
            option = ask("Local server [Enter to cancel] › ").strip()
            if option not in map(str, range(1, len(providers) + 1)):
                return
            provider = providers[int(option) - 1]
            choice = pick(provider)
            if choice is None:
                return
            if choice.provider != provider or not usable_model(choice.name):
                raise ValueError("Select an available local chat model.")
            check_sensitive(choice.name)
            session.routes[role] = choice
    for role in ROLES:
        model = session.routes.get(role)
        label = (
            f"{model.provider} · {clean(model.name)}"
            if model
            else "current model (local only)"
        )
        print(f"  /{role} · {label}")
    print(
        "  /route team|agents|parallel [reset] · this project until exit · no fallback"
    )


@contextmanager
def routed(session, role):
    model = session.routes.get(role)
    if model is None:
        yield
        return
    original = session.model
    session.model = model
    try:
        yield
    finally:
        session.model = original
