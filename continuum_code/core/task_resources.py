"""Per-command inference limits and local task selection. No permission grants."""

import resource
import sys
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from continuum_code.core import telemetry
from continuum_code.terminal.language import t

ROLES = ("team", "agents", "parallel")
plan_charge = ContextVar("plan_charge", default=None)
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
    cli_cpu: float = 0
    duration: float = 0
    workers: int = 2
    latencies: list[float] = field(default_factory=list)
    reading: float = 0
    writing: float = 0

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
    allowance = meter.reserve(count, requested) if meter else requested
    if charge := plan_charge.get():
        charge(count)
    return allowance


def timeout(default):
    meter = current.get()
    return meter.timeout(default) if meter else default


def plan_workers(options, hardware):
    memory, cores, pressure = hardware
    if options["workers"] == "single":
        return 1, t("single agent mode")
    if options["low_power"]:
        return 1, t("low power")
    if memory is None or cores is None:
        return 1, t("hardware details unavailable")
    if memory < 16384 or cores < 4:
        return 1, t("limited hardware")
    if pressure is not None and pressure != 1:
        return 1, t("memory pressure")
    return 2, "automatic"


def record_latency(start, reading=None):
    if meter := current.get():
        total = time.monotonic() - start
        meter.latencies.append(total)
        if reading is not None:
            reading = min(reading, total)
            meter.reading += reading
            meter.writing += total - reading


@contextmanager
def measure(session):
    options = session.preferences.options
    meter = Meter(
        *(
            options[key]
            for key in ("model_calls", "output_cap", "model_seconds", "client_mb")
        )
    )
    start, cpu = time.perf_counter(), time.process_time()
    token = current.set(meter)
    try:
        yield meter
    finally:
        current.reset(token)
        if meter.started is not None:
            meter.elapsed = time.monotonic() - meter.started
            meter.cli_cpu = time.process_time() - cpu
            meter.duration = time.perf_counter() - start
            session.last_meter = meter


def describe(session):
    p = session.preferences.options
    print(
        t(
            "  Per command · {model_calls} model calls · up to {output_cap} output tokens each",
            model_calls=p["model_calls"],
            output_cap=p["output_cap"],
        )
    )
    window = f"{p['model_seconds']} s" if p["model_seconds"] else t("no limit")
    peak = f"{p['client_mb']} MiB" if p["client_mb"] else t("no limit")
    print(
        t(
            "  Inference window · {window} · CLI peak budget · {peak}",
            window=window,
            peak=peak,
        )
    )
    print(
        t(
            "  CLI peak · {value:.1f} MiB · excludes model servers and workers",
            value=peak_mb(),
        )
    )
    hardware = telemetry.hardware()
    workers, reason = plan_workers(p, hardware)
    ram, cores, _ = hardware
    gpu = telemetry.gpu_percent()
    system_ram = f"{ram / 1024:g} GiB" if ram else t("unavailable")
    load = f"{gpu:g}%" if gpu is not None else t("unavailable")
    print(
        t(
            "  System RAM · {system_ram} · logical CPUs {value} · GPU now {load} (system-wide)",
            system_ram=system_ram,
            value=cores or "unavailable",
            load=load,
        )
    )
    print(
        t(
            "  /parallel · up to {workers} concurrent · {reason}",
            workers=workers,
            reason=t(reason),
        )
    )
    meter = session.last_meter
    if meter:
        print(
            t(
                "  Last inference window · {used}/{calls} calls reserved · {elapsed:.2f} s through command end",
                used=meter.used,
                calls=meter.calls,
                elapsed=meter.elapsed,
            )
        )
        print(
            t(
                "  CLI CPU · {cli_cpu:.3f} s over {duration:.2f} s wall time · parent process only",
                cli_cpu=meter.cli_cpu,
                duration=meter.duration,
            )
        )
        times = meter.latencies
        if times:
            print(
                t(
                    "  Model requests · {times} · mean {value:.2f} s · max {times2:.2f} s",
                    times=len(times),
                    value=sum(times) / len(times),
                    times2=max(times),
                )
            )
        if meter.reading or meter.writing:
            print(
                t(
                    "  Time split · reading the prompt {reading:.1f} s · writing {writing:.1f} s",
                    reading=meter.reading,
                    writing=meter.writing,
                )
            )
    print(t("  Adjust limits in /settings Agent. Server limits may be lower."))


def configure(session, arg, pick):
    from continuum_code.agents.review import check_sensitive
    from continuum_code.models.providers import LOCAL, usable_model
    from continuum_code.terminal.console_view import ask
    from continuum_code.workspace.workspace import clean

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
            option = ask(t("Local server [Enter to cancel] › ")).strip()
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
            else t("current model (local only)")
        )
        print(f"  /{role} · {label}")
    print(
        t(
            "  /route team|agents|parallel [reset] · this project until exit · no fallback"
        )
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
