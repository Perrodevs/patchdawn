"""Run the installed MCP demo and a slow server in a disposable terminal."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from install import install
from mcp_client import demo_source


def trial(folder, *, with_model):
    project = folder / "Mi proyecto"
    project.mkdir()
    source = project / "ejemplo.py"
    original = "def monto_total(): return 123\n"
    source.write_text(original)
    slow = folder / "servidor lento.py"
    slow.write_bytes(
        demo_source().replace(
            b'if method != "tools/call":',
            b'if method == "tools/call": __import__("time").sleep(20)\n    if method != "tools/call":',
        )
    )
    binary = folder / "bin/continuum"
    install(binary)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf-8",
        timeout=15,
    )
    c.logfile_read = sys.stdout

    def confirm(command):
        c.sendline(command)
        c.expect_exact("[s/N] ")
        c.sendline("s")

    try:
        c.expect_exact("Proyecto › ")
        c.sendline("2")
        c.expect_exact("Modo › ")
        c.sendline("3")
        c.expect_exact("❯ ")
        c.sendline("/read ejemplo.py")
        c.expect_exact("❯ ")
        confirm("/mcp demo")
        c.expect_exact("guardar · bloqueada")
        c.expect_exact("❯ ")
        c.sendline("/mcp call guardar {}")
        c.expect_exact("Bloqueada · MCP")
        c.expect_exact("❯ ")
        confirm("/mcp file simbolos ejemplo.py")
        c.expect_exact("Línea 1 · función monto_total")
        c.expect_exact("❯ ")
        if with_model:
            confirm("/mcp ask ¿Cómo se llama la función y en qué línea está?")
            c.expect_exact("Modelo local ·", timeout=125)
            c.expect_exact("❯ ")
            answer = c.before.lower()
            assert (
                "monto_total" in answer
                and "1" in answer
                and "no se puede" not in answer
            ), answer
        c.sendline("/mcp disconnect")
        c.expect_exact("MCP desconectado.")
        c.expect_exact("❯ ")
        confirm("/mcp connect " + str(slow))
        c.expect_exact("❯ ")
        confirm("/mcp call simbolos {}")
        # The server sleeps after the confirmed request.
        c.expect(pexpect.TIMEOUT, timeout=0.5)
        c.sendcontrol("c")
        c.expect_exact("Cancelado.", timeout=3)
        c.expect_exact("❯ ")
        c.sendline("/mcp list")
        c.expect_exact("MCP desconectado")
        c.expect_exact("❯ ")
        c.sendline("/history")
        c.expect_exact("Fragmento de ejemplo.py")
        c.expect_exact("❯ ")
        c.sendline("/exit")
        c.expect(pexpect.EOF)
        assert source.read_text() == original
    finally:
        c.close(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as temp:
        trial(Path(temp), with_model="--qwen" in sys.argv)
