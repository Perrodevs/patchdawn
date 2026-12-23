"""Local-only preferences and diagnostics. No project content leaves the client."""

import json
import os
import sys
import tempfile
from pathlib import Path

from continuum_code.execution.runner import node_executable
from continuum_code.memory.storage import home
from continuum_code.models.providers import LOCAL, Model, models, usable_model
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


def doctor(session):
    print(f"  Continuum Code {VERSION} · Python {sys.version.split()[0]}")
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
        "sandbox-exec available"
        if os.access("/usr/bin/sandbox-exec", os.X_OK)
        else "sandbox-exec missing, execution disabled",
    )
    print(
        "  JavaScript ·",
        "Node detected"
        if node_executable(session.root)
        else "Optional Node runtime missing",
    )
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
    else:
        print("  × Current model unavailable. Load a model and run /setup.")
