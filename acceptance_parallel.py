"""Exercise parallel proposals, cancellation and recovery with local Qwen."""

import os
import shlex
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pexpect

from acceptance_local import DEFAULT, choose_edit_mode, configure
from install import SOURCE, install


def trial(folder, binary):
    project = folder / "Tienda temporal"
    shutil.copytree(SOURCE / "examples/tienda", project)
    path = project / "tienda.py"
    original = path.read_bytes()
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    multiply = (
        "Reemplaza solo 'return precio + cantidad' por 'return precio * cantidad'."
    )
    subtract = (
        "Reemplaza solo 'return precio + cantidad' por 'return precio - cantidad'."
    )
    improve = "Cambia solo el texto 'Se requieren valores no negativos' por 'Precio y cantidad deben ser no negativos'."
    command = "/parallel tienda.py | " + multiply + " | tienda.py | "

    for phase in ("prepare", "resume"):
        c = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=105,
        )
        c.logfile_read = sys.stdout

        def reply(prompt, answer, c=c):
            assert c.expect_exact([prompt, "❯ "]) == 0, c.before
            c.sendline(answer)

        try:
            reply("Proyecto › ", "2")
            c.expect_exact(DEFAULT)
            c.expect_exact("Modo › ")
            choose_edit_mode(c)
            if phase == "prepare":
                reply("❯ ", command + improve)
                reply("[s/N] ", "n")
                c.expect_exact("Cancelado antes")
                reply("❯ ", command + improve)
                reply("[s/N] ", "s")
                c.expect_exact("A y B en curso")
                time.sleep(0.35)  # Interrupt during inference, after worker startup.
                c.sendcontrol("c")
                c.expect_exact("Cancelado")
                reply("❯ ", "/diff")
                c.expect_exact("Sin propuestas pendientes")
                reply("❯ ", command + subtract)
                reply("[s/N] ", "s")
                assert (
                    c.expect_exact(["Conflicto en tienda.py · línea 5", "❯ "]) == 0
                ), c.before
                assert (
                    "return precio * cantidad" in c.before
                    and "return precio - cantidad" in c.before
                )
                reply("❯ ", "/diff")
                c.expect_exact("Sin propuestas pendientes")
                assert path.read_bytes() == original
                reply("❯ ", command + improve)
                reply("[s/N] ", "s")
                assert c.expect_exact(["Vista previa conjunta", "❯ "]) == 0, c.before
                c.expect_exact("Original intacto")
                assert (
                    "Precio y cantidad deben ser no negativos" in c.before
                    and "return precio * cantidad" in c.before
                )
                reply("❯ ", "/test")
                reply("[s/N] ", "s")
                c.expect_exact("Pruebas superadas")
            else:
                reply("❯ ", "/resume")
                c.expect_exact("Propuestas recuperadas")
                reply("❯ ", "/apply")
                reply("[s/N] ", "n")
                c.expect_exact("❯ ")
                assert path.read_bytes() == original
                c.sendline("/apply")
                reply("[s/N] ", "s")
                c.expect_exact("Aplicado")
                assert "return precio * cantidad" in path.read_text()
                assert "Precio y cantidad deben ser no negativos" in path.read_text()
                reply("❯ ", "/test")
                reply("[s/N] ", "s")
                c.expect_exact("Pruebas superadas")
                reply("❯ ", "/undo tienda.py")
                reply("[s/N] ", "s")
                c.expect_exact("Deshecho")
                # A second fixture with two independent targets and guided input.
                pair = [project / "uno.py", project / "dos.py"]
                for item, value in zip(pair, ("uno", "dos")):
                    item.write_text(f"{value} = 0\n")
                reply("❯ ", "/parallel")
                for label, item, value in zip("AB", pair, (1, 2)):
                    reply(f"Archivo {label} › ", item.name)
                    reply(
                        f"Objetivo {label} › ",
                        f"Cambia el valor de {item.stem} de 0 a {value}.",
                    )
                reply("[s/N] ", "s")
                assert c.expect_exact(["Vista previa conjunta", "❯ "]) == 0, c.before
                reply("❯ ", "/apply")
                reply("[s/N] ", "s")
                c.expect_exact("❯ ")
                for item, value in zip(pair, (1, 2)):
                    assert "Aplicado " + item.name in c.before
                    assert item.read_text().strip() == f"{item.stem} = {value}"
                for item in pair:
                    c.sendline("/undo " + item.name)
                    reply("[s/N] ", "s")
                    c.expect_exact("Deshecho")
                    if item == pair[0]:
                        c.expect_exact("❯ ")
                    assert item.read_text() == f"{item.stem} = 0\n"
            reply("❯ ", "/exit")
            c.expect(pexpect.EOF)
            assert path.read_bytes() == original
        finally:
            c.close(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as temp:
        folder = Path(temp)
        binary = folder / "bin/continuum"
        install(binary)
        trial(folder, binary)
    print("OK · cancelación, conflicto, combinación, reanudación y deshacer")
