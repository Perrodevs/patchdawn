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
        "patchdawn",
        cwd=d,
        env={
            **os.environ,
            "CONTINUUM_HOME": str(Path(d) / ".state"),
            "CONTINUUM_SIMPLE": "1",
        },
        encoding="utf8",
        timeout=125,
    )
    c.logfile = sys.stdout

    def send(prompt, line):
        c.expect_exact(prompt)
        c.sendline(line)

    send("Project › ", "2")
    send("Mode › ", "")
    send("❯ ", "/test")
    send("[y/N] ", "s")
    c.expect_exact("FAILED")
    send("❯ ", "Fix addition in calc.py")
    send("[y/N] ", "s")
    c.expect_exact("Tests passed")
    assert p.read_text() == orig
    send("[y/N] ", "s")
    send("❯ ", "/undo")
    assert p.read_text() != orig
    send("[y/N] ", "s")
    send("❯ ", "/exit")
    c.expect(pexpect.EOF)
    assert p.read_text() == orig
