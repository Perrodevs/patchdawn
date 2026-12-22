"""Create a web project with a local model, check it and undo in a disposable folder."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import usage
from acceptance_local import configure
from continuum import Session
from web_check import web_ready


def trial(project, mode):
    project.mkdir()
    session = Session(project)
    session.mode = mode
    answers = []

    def confirm(question):
        answers.append(question)
        print(question, flush=True)
        return "s" if "Ejecutar" in question or "Revertir" in question else "n"

    try:
        with patch("builtins.input", side_effect=confirm):
            session.command(
                "Crea una web con tres archivos separados index.html, style.css y app.js en la raíz. Un botón incrementa un contador visible desde 0. Usa solo rutas relativas y JavaScript local."
            )
            assert any("navegador local" in q for q in answers)
            assert [i["test_result"] for i in session.history if "test_result" in i][-1]
            if mode == "aislado":
                assert not list(project.iterdir()) and len(session.pending()) == 3
                with patch("builtins.input", return_value="s"):
                    session.command("/apply")
            assert len(session.store.last_batch()) == 3
            assert {p.suffix for p in project.rglob("*") if p.is_file()} == {
                ".html",
                ".css",
                ".js",
            }
            session.command("/batch undo")
            assert not any(p.is_file() for p in project.rglob("*"))
            print(mode, usage.summary(session.store), "OK")
    finally:
        session.store.db.close()


if __name__ == "__main__":
    assert web_ready()
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as folder:
        os.environ["CONTINUUM_HOME"] = folder + "/state"
        configure(os.environ)
        for mode in ("aislado", "directo"):
            trial(Path(folder) / mode, mode)
