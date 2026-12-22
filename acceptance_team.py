"""Interactive comparison on disposable projects with the same local model."""

import argparse
import json
import os
import re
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

PAIR = (
    "subtotal.py",
    {
        "subtotal.py": "# cambio manual\ndef subtotal(precio, cantidad):\n    return precio + cantidad\n",
        "envio.py": "# cambio manual\ndef envio(importe):\n    return 5 if importe > 25 else 0\n",
        "test_pedido.py": """import unittest
from subtotal import subtotal
from envio import envio

class Pedido(unittest.TestCase):
    def test_piezas(self):
        self.assertEqual(subtotal(8, 3), 24)

    def test_envio(self):
        self.assertEqual(envio(24), 5)
        self.assertEqual(envio(25), 0)
        self.assertEqual(envio(26), 0)

    def test_pedido(self):
        importe = subtotal(8, 3)
        self.assertEqual(importe + envio(importe), 29)
""",
    },
    "Multiplica precio por cantidad. Para 8 y 3 se espera 24. Conserva el comentario. | envio.py | Cobra 5 si el importe es menor que 25 y 0 en otro caso. Para 24 se espera 5. Conserva el comentario.",
)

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


def transcript(text):
    # macOS PTYs sometimes emit CR CR LF. Preserve every line and space.
    return re.sub(r"\r+\n", "\n", text)


def run(folder, binary, case, mode):
    name, files, goal = case
    pair = mode in ("pair", "pair-local")
    paths = [name, "envio.py"] if pair else [name]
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
            if mode == "pair-local":
                c.sendline("2")
                c.expect_exact("¿Autorizar edición directa")
                c.expect_exact("[s/N] ")
                c.sendline("s")
            else:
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
        # The trailing prompt changes from Local to Aislado on /resume.
        body, _, prompt = transcript(c.before).rpartition("\n◇ ")
        if mode != "legacy":
            assert prompt, c.before
        return transcript("".join([*chunks, body if prompt else c.before]))

    def unchanged():
        assert {
            p.name: p.read_text() for p in project.iterdir() if p.is_file()
        } == files

    c = launch()
    try:
        start = time.monotonic()
        if mode == "team" or pair:
            out = step(
                ("/team pair " if pair else "/team ") + f"{name} | {goal}",
                ("modelo local", "s"),
                ("copias restringidas", "s"),
            )
            assert "Antes · fallo" in out and "Propuesta · superadas" in out, out
            examples = [part.splitlines()[0] for part in out.split("│ Ejemplo · ")[1:]]
            example = examples[0]
            if name == "config.py":
                assert "[1]" in example and "json_module" not in example, example
            else:
                assert json.loads(example) == [8, 3], example
            expected = "[1]" if name == "config.py" else "24"
            if pair:
                assert "8/8" in out and len(examples) == 2, out
                assert json.loads(examples[1]) == [24], out
                assert "Resultado previsto · 5\n" in out, out
            else:
                assert "4/4" in out, out
            assert f"Resultado previsto · {expected}\n" in out, out
        else:
            assert "Verificación fallida" in step("/test", ("Ejecutar", "s"))
            out = step(goal, ("Ejecutar", "s"), ("Integrar", "n"))
            assert "Pruebas superadas" in out, out
        duration = time.monotonic() - start
        unchanged()
        diff = step("/diff")
        assert all("+++ " + path in diff for path in paths), diff
        if mode == "team" or pair:
            report = step("/team last")
            assert "Propuesta · superadas" in report
            if pair:
                step("/apply", ("original", "n"))
                unchanged()
            c.sendline("/exit")
            c.expect(pexpect.EOF)
            c.close()
            c = launch()
            assert "Propuestas recuperadas" in step("/resume")
            assert report == step("/team last")
            assert diff == step("/diff")
            if pair:
                step("/apply " + name, ("Integración parcial", "n"))
                unchanged()
            step("/apply", ("original", "n"))
            unchanged()
        assert "Aplicado" in step("/apply", ("original", "s"))
        for path in paths:
            assert (project / path).read_text() != files[path]
            if "cambio manual" in files[path]:
                assert "cambio manual" in (project / path).read_text()
        assert "Pruebas superadas" in step("/test", ("Ejecutar", "s"))
        for path in paths:
            assert "Deshecho" in step("/undo " + path, ("Deshacer", "s"))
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
    parser.add_argument(
        "--mode",
        choices=("team", "solo", "legacy", "pair", "pair-local"),
        default="team",
    )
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
        for case in [PAIR] if args.mode in ("pair", "pair-local") else CASES:
            run(folder, binary, case, args.mode)
