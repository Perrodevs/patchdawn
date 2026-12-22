"""Exercise a real interactive local chat in a disposable pseudo-terminal."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from acceptance_local import choose_edit_mode, configure
from install import install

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

    def seen(t):
        c.expect_exact(t)
        print(t, flush=True)

    try:
        seen("Proyecto › ")
        c.sendline("2")
        seen("Modo › ")
        choose_edit_mode(c)
        seen("Escribe un mensaje")
        c.send("/")
        seen("/team")
        c.send("\x1b[B")
        seen("› /web")
        c.send("\x1b")
        seen("contexto")
        c.send("\x15/status\r")
        seen("archivos de texto")
        c.setwinsize(22, 60)
        seen("contexto")
        c.sendline("Saluda con una palabra")
        seen("Análisis")
        seen("• ")
        seen("contexto")
        c.sendline("Describe en detalle cinco formas de organizar un proyecto")
        seen("Análisis")
        c.send("\x1b[200~borrador\x1b[201~")
        seen("borrador")
        c.send("\x1b")
        seen("Cancelado")
        seen("borrador")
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
        seen("Proyecto › ")
        c.sendline("2")
        seen("Modo › ")
        choose_edit_mode(c)
        seen("Escribe un mensaje")
        c.sendline("/resume " + session)
        seen("contexto")
        c.send("\x04")
        seen("/resume " + session)
        seen("Tokens")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
