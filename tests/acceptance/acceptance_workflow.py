"""Run the installed app's local workflow using a real browser and simulated model.

Requires the existing optional Playwright environment. Uses a fresh HOME, project
and data directory. No release or model is downloaded.
"""

import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def installed(binary, phase, folder):
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sys.path.insert(0, binary)
    from continuum_code.agents.away import watch_row
    from continuum_code.core.app import Session
    from continuum_code.integrations.procedures import find
    from continuum_code.terminal import language

    project = Path(folder)
    history = [{"role": "user", "content": "Prueba local", "kind": "request"}]
    session = Session(project)
    try:
        if phase == "save":
            session.store.save(history, {}, title="Prueba local")
            session.preferences.update({"attempts": 2})
            language.save("es")
            with patch("builtins.input", side_effect=["s", "Explica los cambios", "n", "s", "s"]):
                session.command("/agents new luna tests pending studio small")
                session.command("/skill add tutor")
                session.command("/away watch luna 1")
            return
        assert session.preferences.options["attempts"] == 2
        assert language.current() == "es"
        assert session.store.load(1)[0] == history
        assert find(session.store.db, "tutor").prompt == "Explica los cambios"
        session.files["index.html"] += "\n<!-- pending -->"
        session.history = history
        session.save()
        with (
            patch("builtins.input", return_value="s"),
            patch("continuum_code.agents.subagents.models", return_value=["small"]),
            patch("continuum_code.agents.subagents.ask", return_value={"reply": "example"}) as ask,
        ):
            session.command("/diff index.html")
            ask.assert_called_once()
            assert watch_row(session.store) is None
            with redirect_stdout(io.StringIO()) as output:
                session.command("/web tour index.html | fill name Ada | click save | expect result Guardado")
            print(output.getvalue())
            assert "Falló el recorrido" in output.getvalue() and "Pendiente" in output.getvalue()
        assert "<!-- pending -->" not in (project / "index.html").read_text()
        assert len(list(Path(os.environ["CONTINUUM_HOME"]).glob("tour-*.jpg"))) == 1
    finally:
        session.store.db.close()


def trial(root):
    from package_macos import NAME, package

    browser = ".local/share/continuum-code/browser-venv"
    # Link the whole environment. On a Mac, Python looks for its packages from
    # the folder of the link, so a link to the interpreter alone misses Playwright.
    target = root / browser
    target.parent.mkdir(parents=True)
    target.symlink_to(Path.home() / browser)
    env = dict(HOME=str(root), CONTINUUM_HOME=str(root / "data"),
               PATH=os.environ["PATH"], PATCHDAWN_NO_UPDATE="1")
    archive = package(root / "build")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(root)
    binary = root / ".local/bin/patchdawn"
    project = root / NAME / "examples/tour"
    python = [sys.executable, "-I", "-B"]
    for phase in ("save", "check"):
        for flags in ([], ["--check"]):
            subprocess.run([*python, "install.py", *flags], cwd=root / NAME, env=env, check=True)
        subprocess.run([*python, str(Path(__file__).resolve()), binary, phase, project],
                       cwd=root, env=env, check=True)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as temp:
            trial(Path(temp).resolve())
    else:
        installed(*sys.argv[1:])
