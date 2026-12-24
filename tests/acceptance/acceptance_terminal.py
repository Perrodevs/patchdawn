"""Exercise a real interactive local chat in a disposable pseudo-terminal."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from install import install
from tests.acceptance.acceptance_local import choose_edit_mode, configure

lab = Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory(dir=lab) as t:
    d = Path(t)
    project = d / "Prueba UI"
    project.mkdir()
    (project / "hola.txt").write_text("hola")
    binary = d / "continuum"
    if len(sys.argv) > 2:
        binary = Path(sys.argv[2]).resolve(strict=True)
    else:
        install(binary)
    env = {
        **os.environ,
        "TERM": "xterm-256color",
        "CONTINUUM_HOME": t + "/state",
        "NO_COLOR": "",
    }
    configure(env)
    env.pop("CONTINUUM_SIMPLE", None)
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf-8",
        timeout=25,
        dimensions=(66, 126),
    )

    c.linesep = "\r"  # Simulate Return. LF is the Ctrl+J editing shortcut.

    def seen(t):
        c.expect_exact(t)
        print(t, flush=True)

    try:
        seen("Project › ")
        c.sendline("2")
        seen("Mode › ")
        choose_edit_mode(c)
        seen("Type a message")
        c.send("/")
        seen("› /chats")
        c.send("\x1b[B")
        seen("› /history")
        c.send("\x1b")
        seen("context")
        c.send("\x15/status\r")
        seen("text files")
        c.setwinsize(22, 60)
        seen("context")
        c.sendline("Say hello in one word")
        seen("Working")
        seen("• ")
        seen("context")
        c.sendline("Describe five ways to organize a project in detail")
        seen("Working")
        c.send("\x1b[200~draft\x1b[201~")
        seen("draft")
        c.send("\x1b")
        seen("Cancelled")
        seen("draft")
        c.send("\x15/exit\r")
        seen("/resume ")
        session = c.readline().strip()
        assert session.isdigit()
        seen("Tokens")
        c.expect(pexpect.EOF)
        c.close()
        c = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=25,
            dimensions=(22, 60),
        )
        seen("Project › ")
        c.sendline("2")
        seen("Mode › ")
        choose_edit_mode(c)
        seen("Type a message")
        c.sendline("/resume " + session)
        seen("context")
        c.send("\x04")
        seen("/resume " + session)
        seen("Tokens")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
