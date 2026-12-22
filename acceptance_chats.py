"""Exercise the real keyboard picker with synthetic conversations and no inference."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from install import install
from storage import Store


def trial(folder, binary):
    state = folder / "estado"
    os.environ["CONTINUUM_HOME"] = str(state)
    project = folder / "Proyecto de prueba"
    project.mkdir()
    original = project / "precio.py"
    original.write_text("precio = 0\n")
    for index in range(25):
        store = Store(project)
        store.save(
            [
                {
                    "role": "user",
                    "content": f"Arreglar importe {index}",
                    "kind": "request",
                }
            ],
            {"precio.py": ["precio = 0\n", "precio = 5\n"]} if index == 1 else {},
            title=f"Sesión {index}",
        )
        store.db.close()
    env = {
        **os.environ,
        "TERM": "xterm-256color",
        "NO_COLOR": "",
        "CONTINUUM_REDUCE_MOTION": "1",
    }
    env.pop("CONTINUUM_SIMPLE", None)
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf-8",
        timeout=12,
        dimensions=(32, 90),
    )
    see = c.expect_exact
    try:
        see("Proyecto › ")
        c.sendline("2")
        see("Modo › ")
        c.sendline("1")
        see("Escribe un mensaje")
        c.send("/cha")
        see("› /chats")
        c.send("\r")
        see("› #25 ")
        c.send("\033[6~")
        see("› #15 ")
        c.send("\033[B")
        see("› #14 ")
        c.setwinsize(17, 48)
        see("Tab filtro")
        c.send("\033")
        see("Escribe un mensaje")
        c.sendline("/chats importe")
        see("Buscar › importe")
        c.send("\t")
        see("Chats pendientes")
        see("› #2 ")
        c.send("\r")
        see("Propuestas recuperadas")
        see("Escribe un mensaje")
        c.sendline("/chats")
        see("› #25 ")
        c.send("\r")
        see("Usa /pause")
        see("Escribe un mensaje")
        c.sendline("/pause")
        see("Sesión pausada")
        see("Escribe un mensaje")
        c.sendline("/chats")
        see("› #2 ")
        c.send("\033[200~sesión 23\r\033[201~")
        see("› #24 ")
        c.send("\r")
        see("Sesión 24 ·")
        see("Escribe un mensaje")
        c.sendline("/exit")
        see("/resume 24")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    store = Store(project)
    try:
        assert len(store.chat_rows()) == 25
        assert store.load(2)[1] == {"precio.py": ["precio = 0\n", "precio = 5\n"]}
        assert original.read_text() == "precio = 0\n"
    finally:
        store.db.close()
    print(
        "OK · 25 chats, teclado, páginas, tamaño, filtro, pegado, pausa y recuperación"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        if len(sys.argv) > 1:
            executable = Path(sys.argv[1]).resolve(strict=True)
        else:
            executable = root / "continuum"
            install(executable)
        trial(root, executable)
