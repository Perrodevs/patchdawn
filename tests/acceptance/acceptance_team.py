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

from continuum_code.terminal.terminal_ui import VERSION
from install import SOURCE, install
from tests.acceptance.acceptance import JAVASCRIPT, PYTHON
from tests.acceptance.acceptance_local import DEFAULT, configure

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


def large_order():
    """Synthetic import tree, one smoke test and 47 non-package test folders."""
    name, original, goal = PAIR
    files = dict(original)
    files["tests/pedidos/test_pedido.py"] = files.pop("test_pedido.py")
    files["test_smoke.py"] = """import unittest
from subtotal import subtotal
from envio import envio

class Smoke(unittest.TestCase):
    def test_imports(self):
        self.assertTrue(callable(subtotal) and callable(envio))
"""
    for zone in range(46):
        imports = []
        checks = []
        for index in range(25):
            module = f"tarifa_{index}"
            rate = 1 + zone * 25 + index
            files[f"tarifas/zona_{zone}/{module}.py"] = (
                f"def costo(piezas):\n    return piezas * {rate}\n"
            )
            imports.append(f"from tarifas.zona_{zone} import {module}")
            checks.append(f"        self.assertEqual({module}.costo(3), {3 * rate})")
        files[f"tests/zona_{zone}/test_zona_{zone}.py"] = "\n".join(
            [
                "import unittest",
                *imports,
                "class Tarifas(unittest.TestCase):",
                "    def test_costos(self):",
                *checks,
                "",
            ]
        )
    return name, files, goal


def transcript(text):
    # macOS PTYs sometimes emit CR CR LF. Preserve every line and space.
    return re.sub(r"\r+\n", "\n", text)


def run(folder, binary, case, mode):
    name, files, goal = case
    pair = mode in ("pair", "pair-local", "scale")
    paths = [name, "envio.py"] if pair else [name]
    project = folder / ("Project " + name)
    project.mkdir()
    for path, text in files.items():
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        (project / path).write_text(text)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    version = "1.0.0" if mode == "legacy" else VERSION

    legacy = mode == "legacy"
    confirm = "[s/N] " if legacy else "[y/N] "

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
        c.expect_exact("Proyecto › " if legacy else "Project › ")
        c.sendline("2")
        c.expect_exact(DEFAULT)
        if mode != "legacy":
            c.expect_exact("Mode › ")
            if mode == "pair-local":
                c.sendline("2")
                c.expect_exact("Allow direct file edits")
                c.expect_exact("[y/N] ")
                c.sendline("s")
            else:
                c.sendline("")
        c.expect_exact("❯ ")
        return c

    def step(command, *answers):
        c.sendline(command)
        chunks = []
        for question, answer in answers:
            if legacy:
                question = {
                    "Run": "Ejecutar",
                    "Apply": "Integrar",
                    "Undo": "Deshacer",
                }.get(question, question)
            assert c.expect_exact([confirm, "❯ "]) == 0 and question in c.before, (
                c.before
            )
            chunks.append(c.before)
            c.sendline(answer)
        assert c.expect_exact(["❯ ", confirm]) == 0, c.before
        # The trailing prompt changes from Local to Aislado on /resume.
        body, _, prompt = transcript(c.before).rpartition("\n◇ ")
        if mode != "legacy":
            assert prompt, c.before
        result = transcript("".join([*chunks, body if prompt else c.before]))
        if legacy:
            for label, current in (
                ("Verificación fallida", "Verification failed"),
                ("Pruebas superadas", "Tests passed"),
                ("Aplicado", "Applied"),
                ("Deshecho", "Undone"),
            ):
                result = result.replace(label, current)
        return result

    def unchanged():
        assert {
            str(p.relative_to(project)): p.read_text()
            for p in project.rglob("*")
            if p.is_file()
        } == files

    c = launch()
    try:
        start = time.monotonic()
        if mode == "team" or pair:
            out = step(
                ("/team pair " if pair else "/team ") + f"{name} | {goal}",
                ("local model", "s"),
                ("restricted copies", "s"),
            )
            if mode == "scale":
                assert out.count("Ran 50 tests") == 2 and "failures=3" in out, out
                assert "48 files test*.py" in out, out
            assert "Before · failed" in out and "Proposal · passed" in out, out
            examples = [part.splitlines()[0] for part in out.split("│ Example · ")[1:]]
            assert examples, "Reviewer returned no usable example.\n" + out
            example = examples[0]
            if name == "config.py":
                assert "[1]" in example and "json_module" not in example, example
            else:
                assert json.loads(example) == [8, 3], example
            expected = "[1]" if name == "config.py" else "24"
            if pair:
                assert "8/8" in out and len(examples) == 2, out
                assert json.loads(examples[1]) == [24], out
                assert "Predicted result · 5\n" in out, out
            else:
                assert "4/4" in out, out
            assert f"Predicted result · {expected}\n" in out, out
        else:
            assert "Verification failed" in step("/test", ("Run", "s"))
            out = step(goal, ("Run", "s"), ("Apply", "n"))
            assert "Tests passed" in out, out
        duration = time.monotonic() - start
        unchanged()
        diff = step("/diff")
        assert all("+++ " + path in diff for path in paths), diff
        if mode == "team" or pair:
            report = step("/team last")
            assert "Proposal · passed" in report
            if pair:
                step("/apply", ("original", "n"))
                unchanged()
            c.sendline("/exit")
            c.expect_exact("    /resume ")
            c.expect(pexpect.EOF)
            c.close()
            c = launch()
            assert "Proposals restored" in step("/resume")
            assert report == step("/team last")
            assert diff == step("/diff")
            if pair:
                step("/apply " + name, ("Partial application", "n"))
                unchanged()
            step("/apply", ("original", "n"))
            unchanged()
        assert "Applied" in step("/apply", ("original", "s"))
        for path in paths:
            assert (project / path).read_text() != files[path]
            if "cambio manual" in files[path]:
                assert "cambio manual" in (project / path).read_text()
        applied = step("/test", ("Run", "s"))
        assert "Tests passed" in applied
        if mode == "scale":
            assert "Ran 50 tests" in applied, applied
        for path in paths:
            assert "Undone" in step("/undo " + path, ("Undo", "s"))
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
        choices=("team", "solo", "legacy", "pair", "pair-local", "scale"),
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
        cases = CASES
        if args.mode == "scale":
            cases = [large_order()]
        elif args.mode in ("pair", "pair-local"):
            cases = [PAIR]
        for case in cases:
            run(folder, binary, case, args.mode)
