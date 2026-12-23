"""Two local models on a disposable copy of the store. No external provider."""

import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import pexpect

from install import SOURCE, install
from tests.acceptance.acceptance_local import (
    DEFAULT,
    OLLAMA,
    PROVIDER,
    choose_edit_mode,
    configure,
)

REVIEWER = "qwen/qwen3.5-9b" if OLLAMA else "qwen2.5-coder-7b-instruct"


def trial(folder, binary):
    project = folder / "Project de prueba"
    shutil.copytree(SOURCE / "examples/tienda", project)
    path = project / "tienda.py"
    old = path.read_bytes()
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf-8",
        timeout=125,
    )
    c.logfile_read = sys.stdout

    def reply(prompt, answer):
        assert c.expect_exact([prompt, "❯ "]) == 0, c.before
        c.sendline(answer)

    try:
        reply("Project › ", "2")
        c.expect_exact(DEFAULT)
        reply("Mode › ", "1")
        reply(
            "❯ ", "Corrige el cálculo de importe en tienda.py y verifica el resultado."
        )
        reply("[y/N] ", "s")
        c.expect_exact("Tests passed")
        c.expect_exact("Apply this change")
        reply("[y/N] ", "n")
        c.expect_exact("❯ ")
        assert path.read_bytes() == old
        if os.environ.get("CONTINUUM_TEST_DIRECT") == "1":
            c.sendline("/apply")
            reply("[y/N] ", "n")
            c.expect_exact("❯ ")
            # Pending changes cannot switch modes. Review the pending /team
            # proposal created in direct mode in a fresh session instead.
            c.sendline("/discard")
            reply("[y/N] ", "s")
            reply("❯ ", "/workspace")
            c.expect_exact("Mode › ")
            choose_edit_mode(c)
            reply(
                "❯ ",
                "/team tienda.py | Multiplica precio por cantidad. Conserva el comentario y la validación de negativos. Para 8 y 3 devuelve 24.",
            )
            reply("[y/N] ", "s")
            reply("[y/N] ", "s")
            c.expect_exact("❯ ")
            assert "Proposal · passed" in c.before
            assert path.read_bytes() == old
        c.sendline(
            "/review tienda.py | El precio y la cantidad son enteros no negativos. ¿Qué devuelve importe con precio=8 y cantidad=3?"
        )
        c.expect_exact("Implementation · " + PROVIDER + " · " + DEFAULT)
        reply("Reviewer for this change [Enter to cancel] › ", "1")
        c.expect_exact("Model [Enter to cancel] › ")
        options = c.before.splitlines()
        index = next(
            line.split()[0] for line in options if line.strip().endswith(REVIEWER)
        )
        assert all(DEFAULT not in line for line in options)
        c.sendline(index)
        c.expect_exact("Reviewer · LM Studio · " + REVIEWER)
        c.expect_exact("Send this review to the local model?")
        assert (
            "return precio * cantidad" in c.before
            and "return precio + cantidad" not in c.before
        )
        reply("[y/N] ", "s")
        c.expect_exact("❯ ")
        result = c.before.partition("│")[2].partition("Completed · 1/1")[0]
        assert (
            "Completed · 1/1" in c.before
            and "Line 5 · return precio * cantidad" in result
        ), c.before
        assert (
            "Predicted result · 24" in result
            and "11" not in result
            and "no cumple" not in result.lower()
        ), result
        assert path.read_bytes() == old
        c.sendline("/agents last")
        c.expect_exact("proposed excerpts · LM Studio · " + REVIEWER)
        reply("❯ ", "/status")
        c.expect_exact(DEFAULT)
        c.expect_exact("1 pending")
        reply("❯ ", "/apply")
        reply("[y/N] ", "s")
        c.expect_exact("Applied")
        reply("❯ ", "/test")
        reply("[y/N] ", "s")
        c.expect_exact("Tests passed")
        reply("❯ ", "/undo tienda.py")
        reply("[y/N] ", "s")
        c.expect_exact("Undone")
        reply("❯ ", "/exit")
        c.expect(pexpect.EOF)
        assert path.read_bytes() == old
    finally:
        c.close(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as temp:
        folder = Path(temp)
        binary = folder / "bin/continuum"
        install(binary)
        trial(folder, binary)
    print("OK · two local models, tests, review, apply and undo")
