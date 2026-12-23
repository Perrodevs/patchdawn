"""Create a web project with a local model, check it and undo in a disposable folder."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import usage
from continuum_code.core.app import Session
from continuum_code.execution.web_check import web_ready
from tests.acceptance.acceptance_local import configure


def trial(project, mode):
    project.mkdir()
    session = Session(project)
    session.mode = mode
    answers = []

    def confirm(question):
        answers.append(question)
        print(question, flush=True)
        return "y" if "Run" in question or "Undo files" in question else "n"

    try:
        with patch("builtins.input", side_effect=confirm):
            session.command(
                "Create a website with three separate files index.html, style.css and app.js in the root. A button increments a visible counter from 0. Use only relative paths and local JavaScript."
            )
            assert any("local browser" in q for q in answers)
            assert [i["test_result"] for i in session.history if "test_result" in i][-1]
            if mode == "isolated":
                assert not list(project.iterdir()) and len(session.pending()) == 3
                with patch("builtins.input", return_value="y"):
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
        for mode in ("isolated", "direct"):
            trial(Path(folder) / mode, mode)
