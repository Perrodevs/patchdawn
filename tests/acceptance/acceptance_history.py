"""Exercise a long local chat in a disposable copy of the development venv's pip."""

import argparse
import json
import os
import shlex
import sqlite3
import sysconfig
import tempfile
import time
from contextlib import closing
from pathlib import Path

import pexpect

from continuum_code.execution.runner import is_python_test, suites
from continuum_code.terminal.terminal_ui import VERSION
from continuum_code.workspace.workspace import snapshot
from install import install
from tests.acceptance.acceptance_local import DEFAULT, choose_edit_mode, configure

TARGET = "pip/_internal/utils/datetime.py"
TESTS = """import datetime
import runpy
import unittest

later = runpy.run_path('pip/_internal/utils/datetime.py')['today_is_later_than']
today = datetime.date.today()

class Dates(unittest.TestCase):
    def test_today(self):
        self.assertFalse(later(*today.timetuple()[:3]))

    def test_before(self):
        self.assertTrue(later(*(today - datetime.timedelta(days=1)).timetuple()[:3]))

    def test_after(self):
        self.assertFalse(later(*(today + datetime.timedelta(days=1)).timetuple()[:3]))
"""


def fixture(project):
    source = Path(sysconfig.get_path("purelib")).resolve() / "pip"
    original = snapshot(source)
    files = {"pip/" + n: text for n, text in original.items() if not is_python_test(n)}
    assert len(files) > 250 and not suites(files)
    assert files[TARGET].count("return today > given") == 1
    files[TARGET] = files[TARGET].replace(
        "return today > given", "return today >= given"
    )
    files["tests/test_fechas.py"] = TESTS
    for key, text in files.items():
        path = project / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    assert snapshot(project) == files
    print(
        "Textos de pip",
        len(files) - 1,
        "y tres tests propias en un archivo",
        flush=True,
    )
    return source, original, files


def trial(folder, binary):
    project = folder / "Project temporal"
    source, original, files = fixture(project)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)

    def launch():
        child = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=130,
        )
        child.expect_exact(VERSION)
        child.expect_exact("Project › ")
        child.sendline("2")
        child.expect_exact(DEFAULT)
        child.expect_exact("Mode › ")
        choose_edit_mode(child)
        child.expect_exact("❯ ")
        return child

    def step(command, *answers):
        c.sendline(command)
        chunks = []
        for question, answer in answers:
            assert c.expect_exact(["[y/N] ", "❯ "]) == 0 and question in c.before, (
                c.before
            )
            chunks.append(c.before)
            c.sendline(answer)
        assert c.expect_exact(["❯ ", "[y/N] "]) == 0, c.before
        return "".join(chunks + [c.before]).replace("\r", "")

    c = launch()
    try:
        start = time.monotonic()
        result = step(
            f"/team {TARGET} | Referencia Magnolia. En today_is_later_than devuelve True solo si hoy es estrictamente posterior a la fecha dada. Si es hoy devuelve False. No modificar parse_iso_datetime.",
            ("local model", "s"),
            ("restricted copies", "s"),
        )
        print(result, flush=True)
        assert "Before · failed" in result and "Proposal · passed" in result
        assert result.count("Ran 3 tests") == 2 and "failures=1" in result
        diff = step("/diff")
        assert "+    return today > given" in diff, diff
        print(
            "Proposal probada en segundos",
            round(time.monotonic() - start, 2),
            flush=True,
        )
        for i in range(90):
            name = ("retry", "filetypes", "urls")[i % 3]
            output = step(f"/read pip/_internal/utils/{name}.py")
            assert "Excerpt from pip/" in output
            if "automatic summary" in output:
                print(i + 1, output.split("✓")[-1].splitlines()[0], flush=True)
        assert snapshot(project) == files
    finally:
        c.close(force=True)
    db = folder / "state/sessions.sqlite3"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        history = json.loads(conn.execute("SELECT history FROM chats").fetchone()[0])
    notes = [i for i in history if i.get("checkpoint")]
    assert len(notes) >= 3 and sum(not i.get("checkpoint") for i in history) == 92
    print("Entradas", len(history), "resúmenes", len(notes), flush=True)
    c = launch()
    try:
        assert "Proposals restored" in step("/resume")
        assert "Fechas" in step("/rename Fechas")
        assert "Session paused" in step("/pause Review de fechas")
        assert "No pending proposals" in step("/diff")
        assert "Review de fechas" in step("/sessions pending")
        assert "/resume 1" in step("/sessions search FECHAS")
        assert snapshot(project) == files
        c.close(force=True)
        c = launch()
        assert "Proposals restored" in step("/resume review de fechas")
        assert "isolated" in step("/status")
        print("OK · pause, search and resume by name", flush=True)
        recovered = step("/diff")
        # Usage changes as history grows. Compare every character above the meter.
        assert "\n◇ " in diff and "\n◇ " in recovered
        assert diff.rsplit("\n◇ ", 1)[0] == recovered.rsplit("\n◇ ", 1)[0]
        assert "Magnolia" in step("/history 1")
        assert "No modificar parse_iso_datetime" in step("/context summary")
        assert "/history 1 " in step("/history search magnolia")
        assert "Tests passed" in step("/test", ("Run", "s"))
        step("/apply", ("Apply", "n"))
        assert snapshot(project) == files
        assert "✓ Applied" in step("/apply", ("Apply", "s"))
        assert (project / TARGET).read_text() == original[TARGET.removeprefix("pip/")]
        assert "Tests passed" in step("/test", ("Run", "s"))
        assert "✓ Undone" in step("/undo " + TARGET, ("Undo", "s"))
        assert snapshot(project) == files
        step("/plan")
        answer = step(
            "Según la primera tarea, ¿cuál fue la referencia y qué función se debía conservar? Responde solo esos dos nombres."
        )
        print(answer, flush=True)
        assert "Magnolia" in answer and "parse_iso_datetime" in answer
        assert snapshot(project) == files
        assert snapshot(source) == original
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("lab", type=Path)
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.lab.resolve()) as temp:
        folder = Path(temp)
        binary = args.binary or folder / "bin/continuum"
        if not args.binary:
            install(binary)
        trial(folder, binary.resolve())
    print("OK · long session, recovery, tests and undo")
