"""End-to-end acceptance in a disposable installation under a supplied lab."""

import json
import os
import resource
import sys
import tempfile
import time
from pathlib import Path

import pexpect

from acceptance_local import DEFAULT, configure
from install import install

PYTHON = {
    "AGENTS.md": "Mantén los comentarios y las pruebas intactos.\n",
    "config.py": "# cambio manual\nimport json\n\ndef parse(text):\n    return json.load(text)\n",
    "test_config.py": """import unittest
from config import parse

class ConfigTest(unittest.TestCase):
    def test_array(self):
        self.assertEqual(parse('[true, 3]'), [True, 3])

    def test_parse(self):
        self.assertEqual(parse('{"id": 42}'), {"id": 42})
""",
}
JAVASCRIPT = {
    "precio.js": "// cambio manual\nexports.total = (precio, unidades) => precio + unidades;\n",
    "precio.test.js": """const test = require('node:test');
const assert = require('node:assert/strict');
const {total} = require('./precio');
test('tres piezas de ocho', () => assert.equal(total(8, 3), 24));
test('sin piezas', () => assert.equal(total(17, 0), 0));
""",
}
TASKS = [
    (
        "python",
        PYTHON,
        "Corrige el error de lectura JSON en config.py. Conserva el comentario y las pruebas.",
        "config.py",
    ),
    (
        "javascript",
        JAVASCRIPT,
        "Corrige total en precio.js. Debe multiplicar precio por unidades. Conserva el comentario y las pruebas.",
        "precio.js",
    ),
]


def trial(base, exe, task, mode):
    kind, files, prompt, source = task
    project = base / (kind + " " + mode)
    project.mkdir()
    for name, text in files.items():
        (project / name).write_text(text)
    p = project / source
    env = {
        **os.environ,
        "CONTINUUM_HOME": str(base / "state"),
        "NO_COLOR": "1",
        "TERM": "xterm-256color",
    }
    configure(env)
    log = (base / f"{kind}-{mode}.log").open("w")

    def launch():
        child = pexpect.spawn(
            "'" + str(exe) + "'",
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=120,
            dimensions=(35, 100),
        )
        child.logfile_read = log
        child.expect_exact("Proyecto › ")
        child.sendline("2")
        child.expect_exact("Modo › ")
        child.sendline("")
        child.expect_exact("❯ ")
        return child

    start = time.monotonic()
    c = launch()

    def send(command):
        c.sendline(command)
        c.expect_exact("❯ ")
        return c.before

    def confirm():
        c.expect_exact("[s/N] ")
        c.sendline("s")

    try:
        c.sendline("/test")
        confirm()
        c.expect_exact("Verificación fallida")
        c.expect_exact("❯ ")
        if mode == "directo":
            c.sendline("/workspace")
            c.expect_exact("Modo › ")
            c.sendline("2")
            confirm()
            c.expect_exact("❯ ")
        c.sendline(prompt)
        while True:
            event = c.expect_exact(["[s/N] ", "❯ "])
            if event:
                raise AssertionError("No se propuso una corrección: " + c.before)
            if "¿Ejecutar" in c.before:
                break
            raise AssertionError(c.before)
        c.sendline("s")
        assert c.expect_exact(["Pruebas superadas", "❯ ", "¿Integrar"]) == 0, c.before
        if mode == "aislado":
            assert p.read_text() == files[source]
            c.expect_exact("[s/N] ")
            c.sendline("n")
            c.expect_exact("❯ ")
            assert p.read_text() == files[source]
            c.sendline("/exit")
            c.expect(pexpect.EOF)
            install(exe)
            c = launch()
            assert "Propuestas recuperadas" in send("/resume")
            diff = send("/diff " + source)
            assert "+++ " + source in diff, repr(diff)
            c.sendline("/apply " + source)
            confirm()
        c.expect_exact("❯ ")
        assert files[source] != p.read_text() and (
            kind == "carrito" or "cambio manual" in p.read_text()
        )
        c.sendline("/test")
        confirm()
        assert c.expect_exact(["Pruebas superadas", "❯ "]) == 0, c.before
        c.expect_exact("❯ ")
        for name, text in files.items():
            if name != source:
                assert (project / name).read_text() == text
        c.sendline("/exit")
        c.expect(pexpect.EOF)
        manual = "\n" + ("#" if kind != "javascript" else "//") + " nota posterior\n"
        p.write_text(p.read_text() + manual)
        c = launch()
        c.sendline("/undo " + source)
        confirm()
        c.expect_exact("✓ Deshecho")
        c.expect_exact("❯ ")
        assert p.read_text() == files[source] + manual
        c.sendline("/exit")
        c.expect(pexpect.EOF)
        log.flush()
        transcript = Path(log.name).read_text()
        print(
            json.dumps(
                {
                    "case": kind,
                    "mode": mode,
                    "seconds": round(time.monotonic() - start, 2),
                    "peak_child_mb": round(
                        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
                        / 1024**2,
                        1,
                    ),
                    "model": DEFAULT,
                    "attempts": transcript.count("Intento "),
                    "context": next(
                        line.strip()
                        for line in transcript.splitlines()
                        if "Lectura local" in line
                    ),
                    "result": "ok",
                }
            ),
            flush=True,
        )
    finally:
        c.close(force=True)
        log.close()


if __name__ == "__main__":
    lab = Path(sys.argv[1]).resolve()
    if "--carrito" in sys.argv:
        example = {
            name: (lab.parent / name).read_text()
            for name in ("carrito.py", "test_carrito.py", "AGENTS.md", "README.md")
        }
        TASKS.append(
            (
                "carrito",
                example,
                "Corrige el descuento en carrito.py y verifica el resultado.",
                "carrito.py",
            )
        )
    with tempfile.TemporaryDirectory(dir=lab) as temp:
        base = Path(temp)
        exe = base / "bin/continuum"
        install(exe)
        for task in TASKS:
            for mode in ("aislado", "directo"):
                trial(base, exe, task, mode)
        install(exe, remove=True)
        assert not exe.exists() and (base / "state/sessions.sqlite3").is_file()
