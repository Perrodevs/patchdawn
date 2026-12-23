"""Infrastructure snapshots within the existing terminal pager."""

import os
import shutil
import time

from continuum_code.core import task_resources, telemetry
from continuum_code.integrations.nodes import node_registry, nodes
from continuum_code.memory import observations
from continuum_code.models import model_router, providers
from continuum_code.terminal import console_view as view
from continuum_code.workspace.workspace import clean


def _observed(session):
    for provider in providers.LOCAL:
        yield provider, None
    for node in node_registry.nodes(session.store.db).values():
        yield "node:" + node.name, node
    if session.model.provider in providers.CLOUD:
        yield session.model.provider, None


def diagnose(session):
    print("  Model routing ·", model_router.policy(session))
    for name, node in _observed(session):
        if node:
            auth = (
                ("credential present" if os.getenv(node.key) else "credential missing")
                if node.key
                else "anonymous"
            )
            print("  ", name, auth, "·", observations.lines(name, node)[0])
    print("  /monitor · observed activity · /nodes status NAME to probe")


def _local():
    ram, cores, pressure = telemetry.hardware()
    free = shutil.disk_usage(".").free
    yield f"  Local CLI · {task_resources.peak_mb():.1f} MiB peak · {time.process_time():.2f} CPU seconds"
    details = []
    if ram is not None:
        details.append(f"{ram} MiB physical RAM")
    if cores:
        details.append(f"{cores} logical CPUs")
    if pressure is not None:
        details.append(f"pressure level {pressure}")
    if (gpu := telemetry.gpu_percent()) is not None:
        details.append(f"GPU {gpu:.1f}%")
    yield "  " + " · ".join(
        [*details, f"{free / 2**30:.1f} GiB free on working volume"]
    )


def show(session, arg, yes):
    if arg:
        from continuum_code.integrations.nodes import node_agent

        model_router.require_external(session)
        node = node_registry.get(session.store.db, arg)
        nodes.describe(node)
        if not yes(
            "Read optional hardware metrics at this base path + /continuum/metrics?"
        ):
            return
        with view.working("Hardware sample"):
            lines = node_agent.sample(node)
        view.details([f"  Node Agent · {node.name}", *("  " + s for s in lines)])
        return
    lines = [
        f"  Infrastructure · {observations.active()} active requests · this process",
        *_local(),
    ]
    for name, node in _observed(session):
        lines.append("  " + name)
        lines.extend("    " + s for s in observations.lines(name, node))
    lines.append(
        "  /nodes status NAME · probe models   /monitor NAME · optional hardware"
    )
    view.details(lines)


def benchmark(session, arg, yes):
    if arg:
        return nodes.command(session, "benchmark " + arg, yes)
    model = session.model
    if model.node:
        nodes.check_selection(session)
        return nodes.command(
            session, "benchmark " + model.node.name + " " + model.name, yes
        )
    if model.provider not in providers.LOCAL:
        raise ValueError("Select a local model or approved node to benchmark.")
    if yes(
        f"Send a fixed OK prompt to {model.provider} · {clean(model)} without project data?"
    ):
        nodes.benchmark(model)
        view.details(observations.lines(model.provider))
