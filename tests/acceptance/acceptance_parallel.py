"""Exercise parallel proposals, cancellation and recovery with local Qwen."""

import os
import shlex
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pexpect

from install import SOURCE, install
from tests.acceptance.acceptance_local import DEFAULT, choose_edit_mode, configure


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
            reply("Project › ", "2")
            c.expect_exact(DEFAULT)
            c.expect_exact("Mode › ")
            choose_edit_mode(c)
            if phase == "prepare":
                reply("❯ ", command + improve)
                reply("[y/N] ", "n")
                c.expect_exact("Cancelled before")
                reply("❯ ", command + improve)
                reply("[y/N] ", "s")
                c.expect_exact(["A and B running", "A running · B queued"])
                time.sleep(0.35)  # Interrupt during inference, after worker startup.
                c.sendcontrol("c")
                c.expect_exact("Cancelled")
                reply("❯ ", "/diff")
                c.expect_exact("No pending proposals")
                reply("❯ ", command + subtract)
                reply("[y/N] ", "s")
                assert c.expect_exact(["Conflict in tienda.py · line 5", "❯ "]) == 0, (
                    c.before
                )
                assert (
                    "return precio * cantidad" in c.before
                    and "return precio - cantidad" in c.before
                )
                reply("❯ ", "/diff")
                c.expect_exact("No pending proposals")
                assert path.read_bytes() == original
                reply("❯ ", command + improve)
                reply("[y/N] ", "s")
                assert c.expect_exact(["Combined preview", "❯ "]) == 0, c.before
                c.expect_exact("Original unchanged")
                assert (
                    "Precio y cantidad deben ser no negativos" in c.before
                    and "return precio * cantidad" in c.before
                )
                reply("❯ ", "/test")
                reply("[y/N] ", "s")
                c.expect_exact("Tests passed")
            else:
                reply("❯ ", "/resume")
                c.expect_exact("Proposals restored")
                reply("❯ ", "/apply")
                reply("[y/N] ", "n")
                c.expect_exact("❯ ")
                assert path.read_bytes() == original
                c.sendline("/apply")
                reply("[y/N] ", "s")
                c.expect_exact("Applied")
                assert "return precio * cantidad" in path.read_text()
                assert "Precio y cantidad deben ser no negativos" in path.read_text()
                reply("❯ ", "/test")
                reply("[y/N] ", "s")
                c.expect_exact("Tests passed")
                reply("❯ ", "/undo tienda.py")
                reply("[y/N] ", "s")
                c.expect_exact("Undone")
                # A second fixture with two independent targets and guided input.
                pair = [project / "uno.py", project / "dos.py"]
                for item, value in zip(pair, ("uno", "dos")):
                    item.write_text(f"{value} = 0\n")
                reply("❯ ", "/parallel")
                for label, item, value in zip("AB", pair, (1, 2)):
                    reply(f"File {label} › ", item.name)
                    reply(
                        f"Goal {label} › ",
                        f"Cambia el valor de {item.stem} de 0 a {value}.",
                    )
                reply("[y/N] ", "s")
                assert c.expect_exact(["Combined preview", "❯ "]) == 0, c.before
                reply("❯ ", "/apply")
                reply("[y/N] ", "s")
                c.expect_exact("❯ ")
                for item, value in zip(pair, (1, 2)):
                    assert "Applied " + item.name in c.before
                    assert item.read_text().strip() == f"{item.stem} = {value}"
                for item in pair:
                    c.sendline("/undo " + item.name)
                    reply("[y/N] ", "s")
                    c.expect_exact("Undone")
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
    print("OK · cancel, conflict, merge, resume and undo")
