"""Run the installed MCP demo and a slow server in a disposable terminal."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from continuum_code.integrations.mcp.mcp_client import demo_source
from install import install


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
        c.expect_exact("[y/N] ")
        c.sendline("s")

    try:
        c.expect_exact("Project › ")
        c.sendline("2")
        c.expect_exact("Mode › ")
        c.sendline("3")
        c.expect_exact("❯ ")
        c.sendline("/read ejemplo.py")
        c.expect_exact("❯ ")
        confirm("/mcp demo")
        c.expect_exact("save · blocked")
        c.expect_exact("❯ ")
        c.sendline("/mcp call save {}")
        c.expect_exact("Blocked · MCP")
        c.expect_exact("❯ ")
        confirm("/mcp file symbols ejemplo.py")
        c.expect_exact("Line 1 · function monto_total")
        c.expect_exact("❯ ")
        if with_model:
            confirm("/mcp ask ¿Cómo se llama la función y en qué línea está?")
            c.expect_exact("Local model ·", timeout=125)
            c.expect_exact("❯ ")
            answer = c.before.lower()
            assert (
                "monto_total" in answer
                and "1" in answer
                and "no se puede" not in answer
            ), answer
        c.sendline("/mcp disconnect")
        c.expect_exact("MCP disconnected.")
        c.expect_exact("❯ ")
        confirm("/mcp connect " + str(slow))
        c.expect_exact("❯ ")
        c.sendline("/mcp call symbols {}")
        c.expect_exact("MCP arguments do not match the input schema.")
        c.expect_exact("❯ ")
        confirm('/mcp call symbols {"text":"def valid(): pass"}')
        # The server sleeps after the confirmed request.
        assert c.expect_exact(["❯ ", pexpect.TIMEOUT], timeout=0.5) == 1
        c.sendcontrol("c")
        c.expect_exact("Cancelled.", timeout=3)
        c.expect_exact("❯ ")
        c.sendline("/mcp list")
        c.expect_exact("MCP disconnected")
        c.expect_exact("❯ ")
        c.sendline("/history")
        c.expect_exact("Excerpt from ejemplo.py")
        c.expect_exact("❯ ")
        c.sendline("/exit")
        c.expect(pexpect.EOF)
        assert source.read_text() == original
    finally:
        c.close(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as temp:
        trial(Path(temp), with_model="--qwen" in sys.argv)
