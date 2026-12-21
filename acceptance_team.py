"""Interactive comparison on disposable projects with the same local model."""

import argparse
import json
import os
import shlex
import sys
import tempfile
import time
from pathlib import Path

import pexpect

from acceptance import JAVASCRIPT, PYTHON
from install import SOURCE, install
from providers import DEFAULT
from terminal_ui import VERSION

CASES = (
    (
        "config.py",
        PYTHON,
        "Corrige parse en config.py para leer texto JSON con json.loads. Conserva el comentario. Para '[1]' se espera [1].",
    ),
    (
        "precio.js",
        JAVASCRIPT,
        "Corrige total en precio.js para multiplicar precio por unidades. Conserva el comentario. Para 8 y 3 se espera 24.",
    ),
    (
        "tienda.py",
        {
            n: (SOURCE / "examples/tienda" / n).read_text()
            for n in ("tienda.py", "test_tienda.py", "AGENTS.md")
        },
        "En tienda.py multiplica precio por cantidad al calcular importe. Conserva la validación de negativos. Para 8 y 3 se espera 24.",
    ),
)


def run(folder, binary, case, mode):
    name, files, goal = case
    project = folder / ("Proyecto " + name)
    project.mkdir()
    for path, text in files.items():
        (project / path).write_text(text)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    version = "1.0.0" if mode == "legacy" else VERSION

    def launch():
        c = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=150,
        )
        c.logfile_read = sys.stdout
        c.expect_exact(version)
        c.expect_exact("Proyecto › ")
        c.sendline("2")
        c.expect_exact(DEFAULT)
        if mode != "legacy":
            c.expect_exact("Modo › ")
            c.sendline("")
        c.expect_exact("❯ ")
        return c

    def step(command, *answers):
        c.sendline(command)
        chunks = []
        for question, answer in answers:
            assert c.expect_exact(["[s/N] ", "❯ "]) == 0 and question in c.before, (
                c.before
            )
            chunks.append(c.before)
            c.sendline(answer)
        assert c.expect_exact(["❯ ", "[s/N] "]) == 0, c.before
        return "".join([*chunks, c.before])

    def unchanged():
        assert {
            p.name: p.read_text() for p in project.iterdir() if p.is_file()
        } == files

    c = launch()
    try:
        start = time.monotonic()
        if mode == "team":
            out = step(
                f"/team {name} | {goal}",
                ("modelo local", "s"),
                ("copias restringidas", "s"),
            )
            assert "Antes · fallo" in out and "Propuesta · superadas" in out, out
            example = out.split("│ Ejemplo · ", 1)[1].splitlines()[0]
            if name == "config.py":
                assert "[1]" in example and "json_module" not in example, example
            else:
                assert json.loads(example) == [8, 3], example
            expected = "[1]" if name == "config.py" else "24"
            assert "4/4" in out and f"Resultado previsto · {expected}\r\n" in out, out
        else:
            assert "Verificación fallida" in step("/test", ("Ejecutar", "s"))
            out = step(goal, ("Ejecutar", "s"), ("Integrar", "n"))
            assert "Pruebas superadas" in out, out
        duration = time.monotonic() - start
        unchanged()
        diff = step("/diff")
        assert "+++ " + name in diff, diff
        if mode == "team":
            report = step("/team last")
            assert "Propuesta · superadas" in report
            c.sendline("/exit")
            c.expect(pexpect.EOF)
            c.close()
            c = launch()
            assert "Propuestas recuperadas" in step("/resume")
            assert report == step("/team last")
            assert diff == step("/diff")
            step("/apply", ("original", "n"))
            unchanged()
        assert "Aplicado" in step("/apply", ("original", "s"))
        assert (project / name).read_text() != files[name]
        if "cambio manual" in files[name]:
            assert "cambio manual" in (project / name).read_text()
        assert "Pruebas superadas" in step("/test", ("Ejecutar", "s"))
        assert "Deshecho" in step("/undo " + name, ("Deshacer", "s"))
        unchanged()
        c.sendline("/exit")
        c.expect(pexpect.EOF)
        print(
            json.dumps(
                {
                    "version": version,
                    "mode": mode,
                    "file": name,
                    "seconds": round(duration, 2),
                    "result": "ok",
                }
            ),
            flush=True,
        )
    finally:
        c.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("lab", type=Path)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--mode", choices=("team", "solo", "legacy"), default="team")
    args = parser.parse_args()
    if args.mode == "legacy" and not args.binary:
        parser.error("Selecciona un ejecutable local de confianza de la versión 1.0.0.")
    with tempfile.TemporaryDirectory(dir=args.lab.resolve()) as tmp:
        folder = Path(tmp)
        if args.binary:
            binary = args.binary.resolve()
        else:
            binary = folder / "bin/continuum"
            install(binary)
        for case in CASES:
            run(folder, binary, case, args.mode)
