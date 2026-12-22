"""Two local models on a disposable copy of the store. No external provider."""

import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import pexpect

from acceptance_local import DEFAULT, OLLAMA, PROVIDER, choose_edit_mode, configure
from install import SOURCE, install

REVIEWER = "qwen/qwen3.5-9b" if OLLAMA else "qwen2.5-coder-7b-instruct"


def trial(folder, binary):
    project = folder / "Proyecto de prueba"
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
        reply("Proyecto › ", "2")
        c.expect_exact(DEFAULT)
        reply("Modo › ", "1")
        reply(
            "❯ ", "Corrige el cálculo de importe en tienda.py y verifica el resultado."
        )
        reply("[s/N] ", "s")
        c.expect_exact("Pruebas superadas")
        c.expect_exact("¿Integrar el cambio")
        reply("[s/N] ", "n")
        c.expect_exact("❯ ")
        assert path.read_bytes() == old
        if os.environ.get("CONTINUUM_TEST_DIRECT") == "1":
            c.sendline("/apply")
            reply("[s/N] ", "n")
            c.expect_exact("❯ ")
            # Pending changes cannot switch modes. Review the pending /team
            # proposal created in direct mode in a fresh session instead.
            c.sendline("/discard")
            reply("[s/N] ", "s")
            reply("❯ ", "/workspace")
            c.expect_exact("Modo › ")
            choose_edit_mode(c)
            reply(
                "❯ ",
                "/team tienda.py | Multiplica precio por cantidad. Conserva el comentario y la validación de negativos. Para 8 y 3 devuelve 24.",
            )
            reply("[s/N] ", "s")
            reply("[s/N] ", "s")
            c.expect_exact("❯ ")
            assert "Propuesta · superadas" in c.before
            assert path.read_bytes() == old
        c.sendline(
            "/review tienda.py | El precio y la cantidad son enteros no negativos. ¿Qué devuelve importe con precio=8 y cantidad=3?"
        )
        c.expect_exact("Implementación · " + PROVIDER + " · " + DEFAULT)
        reply("Revisor para este cambio [Enter cancela] › ", "1")
        c.expect_exact("Modelo [Enter cancela] › ")
        options = c.before.splitlines()
        index = next(
            line.split()[0] for line in options if line.strip().endswith(REVIEWER)
        )
        assert all(DEFAULT not in line for line in options)
        c.sendline(index)
        c.expect_exact("Revisor · LM Studio · " + REVIEWER)
        c.expect_exact("¿Enviar esta revisión al modelo local?")
        assert (
            "return precio * cantidad" in c.before
            and "return precio + cantidad" not in c.before
        )
        reply("[s/N] ", "s")
        c.expect_exact("❯ ")
        result = c.before.partition("│")[2].partition("Completado · 1/1")[0]
        assert (
            "Completado · 1/1" in c.before
            and "Línea 5 · return precio * cantidad" in result
        ), c.before
        assert (
            "Resultado previsto · 24" in result
            and "11" not in result
            and "no cumple" not in result.lower()
        ), result
        assert path.read_bytes() == old
        c.sendline("/agents last")
        c.expect_exact("fragmentos propuestos · LM Studio · " + REVIEWER)
        reply("❯ ", "/status")
        c.expect_exact(DEFAULT)
        c.expect_exact("1 pendientes")
        reply("❯ ", "/apply")
        reply("[s/N] ", "s")
        c.expect_exact("Aplicado")
        reply("❯ ", "/test")
        reply("[s/N] ", "s")
        c.expect_exact("Pruebas superadas")
        reply("❯ ", "/undo tienda.py")
        reply("[s/N] ", "s")
        c.expect_exact("Deshecho")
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
    print("OK · dos modelos locales, pruebas, revisión, integración y deshacer")
