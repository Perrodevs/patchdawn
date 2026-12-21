import os
import sys
import tempfile
from pathlib import Path

import pexpect

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "calc.py"
    orig = "def add(a,b): return a-b\n"
    p.write_text(orig)
    (Path(d) / "test_calc.py").write_text(
        "import unittest,calc\nclass Check(unittest.TestCase):\n def test_add(self): self.assertEqual(calc.add(2,3),5)\n"
    )
    c = pexpect.spawn(
        "continuum",
        cwd=d,
        env={**os.environ, "CONTINUUM_HOME": str(Path(d) / ".state")},
        encoding="utf8",
        timeout=125,
    )
    c.logfile = sys.stdout

    def send(prompt, line):
        c.expect_exact(prompt)
        c.sendline(line)

    send("Proyecto › ", "2")
    send("Modo › ", "")
    send("❯ ", "/test")
    send("[s/N] ", "s")
    c.expect_exact("FAILED")
    send("❯ ", "Corrige la suma en calc.py")
    send("[s/N] ", "s")
    c.expect_exact("Pruebas superadas")
    assert p.read_text() == orig
    send("[s/N] ", "s")
    send("❯ ", "/undo")
    assert p.read_text() != orig
    send("[s/N] ", "s")
    send("❯ ", "/exit")
    c.expect(pexpect.EOF)
    assert p.read_text() == orig
