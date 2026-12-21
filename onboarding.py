"""Local-only preferences and diagnostics. No project content leaves the client."""

import json
import os
import sys
import tempfile
from pathlib import Path

from providers import LOCAL, Model, models, usable_model
from runner import node_executable
from storage import home
from terminal_ui import VERSION
from workspace import clean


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
    print("  No se pudo leer el modelo local. Usa /setup para configurarlo.")
    return Model()


def remember_model(model):
    if model.provider not in LOCAL or not usable_model(model.name):
        raise ValueError("Solo se puede recordar un modelo local.")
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
        "  Proyecto ·",
        clean(session.root.name),
        "·",
        len(session.files),
        "archivos ·",
        session.mode,
    )
    print(
        "  Carpeta ·",
        "permite escritura" if os.access(session.root, os.W_OK) else "solo lectura",
    )
    print(
        "  Pruebas ·",
        "sandbox-exec disponible"
        if os.access("/usr/bin/sandbox-exec", os.X_OK)
        else "sin sandbox-exec, ejecución deshabilitada",
    )
    print(
        "  JavaScript ·",
        "Node detectado"
        if node_executable(session.root)
        else "Node opcional no encontrado",
    )
    model = session.model
    if model.provider not in LOCAL:
        print(
            "  Proveedor externo ·", model.provider, "· diagnóstico sin envío de datos"
        )
        return
    try:
        available = models(model.provider)
    except ValueError as exc:
        print("  ×", clean(exc))
        print(
            f"  Inicia el servidor de {model.provider} en 127.0.0.1, puerto {LOCAL[model.provider]}. Luego usa /setup."
        )
        return
    print(
        "  Servidor local ·",
        model.provider,
        "·",
        len(available),
        "modelos de chat detectados",
    )
    if model.name in available:
        print("  ✓ Modelo disponible ·", clean(model.name))
    else:
        print("  × El modelo actual no está disponible. Carga un modelo y usa /setup.")
