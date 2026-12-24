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
    print("  Could not read the local model. Use /setup to configure it.")
    return Model()


def remember_model(model):
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError("Only local models can be remembered.")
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
        yield f"Context · {limits.window} tokens requested by PatchDawn"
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
        yield f"Context · {limits.window} tokens" + (
            "" if limits.detected else " assumed · server did not report it"
        )
        return
    if not limits.detected:
        yield f"Context · model not loaded yet · it allows up to {largest} tokens"
        return
    yield f"Context · {limits.window} tokens loaded · the model allows {largest}"
    if limits.window < 16384 <= largest:
        yield (
            "Long chats will be summarized early. In LM Studio, reload the model with "
            "Context Length 16384 if memory allows."
        )


def doctor(session):
    print(f"  PatchDawn {VERSION} · Python {sys.version.split()[0]}")
    print(
        "  Project ·",
        clean(session.root.name),
        "·",
        len(session.files),
        "files ·",
        session.mode,
    )
    print(
        "  Folder ·",
        "writable" if os.access(session.root, os.W_OK) else "read-only",
    )
    print(
        "  Tests ·",
        found + " Execution disabled"
        if (found := sandbox.problem())
        else "isolation available on " + desktop.NAME,
    )
    print(
        "  JavaScript ·",
        "Node detected"
        if node_executable(session.root)
        else "Optional Node runtime missing",
    )
    for line in network.report():
        print(" ", line)
    model = session.model
    if model.provider not in LOCAL:
        print(
            "  External provider ·",
            model.provider,
            "· diagnostics without sending data",
        )
        return
    try:
        available = models(model.provider)
    except ValueError as exc:
        print("  ×", clean(exc))
        print(
            f"  Start the server for {model.provider} at 127.0.0.1, port {LOCAL[model.provider]}. Then use /setup."
        )
        return
    print(
        "  Local server ·",
        model.provider,
        "·",
        len(available),
        "chat models detected",
    )
    if model.name in available:
        print("  ✓ Model available ·", clean(model.name))
        for line in context_report(model):
            print(" ", line)
    else:
        print("  × Current model unavailable. Load a model and run /setup.")
