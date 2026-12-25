"""Local-only preferences and diagnostics. No project content leaves the client."""

import json
import os
import sys
import tempfile
from pathlib import Path

from continuum_code.core import desktop
from continuum_code.execution.runner import node_executable
from continuum_code.memory.context_window import Budget
from continuum_code.memory.storage import home
from continuum_code.models.providers import LOCAL, Model, models, request, usable_model
from continuum_code.security import network, sandbox
from continuum_code.terminal.language import t
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import clean


def preferred_model():
    path = home() / "model.json"
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 4096:
            return Model()
        value = json.loads(path.read_text(encoding="utf-8"))
        if value["provider"] in LOCAL and usable_model(value["name"]):
            return Model(value["provider"], value["name"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    print(t("  Could not read the local model. Use /setup to configure it."))
    return Model()


def remember_model(model):
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError(t("Only local models can be remembered."))
    folder = home()
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "model.json"
        path.write_text(
            json.dumps(
                {"provider": model.provider, "name": model.name}, ensure_ascii=False
            ),
            encoding="utf-8",
        )
        path.chmod(0o600)
        os.replace(path, folder / path.name)


def context_report(model):
    """Compare the context the server loaded with what the model allows."""
    limits = Budget.for_model(model)
    if model.provider != "LM Studio":
        yield t(
            "Context · {window} tokens requested by PatchDawn", window=limits.window
        )
        return
    try:
        entry = next(
            e
            for e in request("LM Studio", "/api/v1/models")["models"]
            if e.get("key") == model.name
            or any(i.get("id") == model.name for i in e.get("loaded_instances", []))
        )
        largest = int(entry["max_context_length"])
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration):
        yield t("Context · {window} tokens", window=limits.window) + (
            "" if limits.detected else t(" assumed · server did not report it")
        )
        return
    if not limits.detected:
        yield t(
            "Context · model not loaded yet · it allows up to {largest} tokens",
            largest=largest,
        )
        return
    yield t(
        "Context · {window} tokens loaded · the model allows {largest}",
        window=limits.window,
        largest=largest,
    )
    if limits.window < 16384 <= largest:
        yield (
            t(
                "Long chats will be summarized early. In LM Studio, reload the model with "
                "Context Length 16384 if memory allows."
            )
        )


def doctor(session):
    print(f"  PatchDawn {VERSION} · Python {sys.version.split()[0]}")
    print(
        t("  Project ·"),
        clean(session.root.name),
        "·",
        len(session.files),
        t("files ·"),
        t(session.mode),
    )
    print(
        t("  Folder ·"),
        t("writable") if os.access(session.root, os.W_OK) else t("read-only"),
    )
    print(
        t("  Tests ·"),
        t(found) + t(" Execution disabled")
        if (found := sandbox.problem())
        else t("isolation available on ") + desktop.NAME,
    )
    print(
        "  JavaScript ·",
        t("Node detected")
        if node_executable(session.root)
        else t("Optional Node runtime missing"),
    )
    for line in network.report():
        print(" ", t(line))
    model = session.model
    if model.provider not in LOCAL:
        print(
            t("  External provider ·"),
            model.provider,
            t("· diagnostics without sending data"),
        )
        return
    try:
        available = models(model.provider)
    except ValueError as exc:
        print("  ×", clean(exc))
        print(
            t(
                "  Start the server for {provider} at 127.0.0.1, port {port}. Then use /setup.",
                provider=model.provider,
                port=LOCAL[model.provider],
            )
        )
        return
    print(
        t("  Local server ·"),
        model.provider,
        "·",
        len(available),
        t("chat models detected"),
    )
    if model.name in available:
        print(t("  ✓ Model available ·"), clean(model.name))
        for line in context_report(model):
            print(" ", t(line))
    else:
        print(t("  × Current model unavailable. Load a model and run /setup."))
