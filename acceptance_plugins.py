"""Verify local plugins in a disposable interactive installation, optionally with Qwen."""

import argparse
import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from acceptance_local import DEFAULT, configure
from install import SOURCE, install


def trial(folder, qwen):
    project = folder / "Mi proyecto"
    project.mkdir()
    binary = folder / "bin/continuum"
    install(binary)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    source = project / "mi archivo.py"
    original = "# TODO: revisar\ndef calcular_total(precio, unidades):\n    return precio * unidades\n"
    source.write_text(original)
    example = SOURCE / "examples/plugins/notas.json"

    def launch(mode):
        c = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=15,
        )
        c.logfile_read = sys.stdout
        c.expect_exact("Proyecto › ")
        c.sendline("2")
        c.expect_exact("Modo › ")
        c.sendline(mode)
        if mode == "2":
            c.expect_exact("[s/N] ")
            c.sendline("s")
        c.expect_exact("❯ ")
        return c

    def action(line, expected, confirm=None):
        c.sendline(line)
        if confirm:
            c.expect_exact("[s/N] ")
            c.sendline(confirm)
        c.expect_exact("❯ ", timeout=125 if "revisar" in line else 15)
        assert expected in c.before, c.before

    c = launch("2")
    try:
        action("/plugin install " + str(example), "Instalado", "s")
        action("/plugin demo", "Instalado", "s")
        action("/plugin run calidad buscar mi archivo.py", "desactivado")
        action("/plugin enable calidad", "Activo", "s")
        action("/plugin run calidad buscar mi archivo.py", "Operación cancelada", "n")
        action("/plugin run calidad buscar mi archivo.py", "1 │ # TODO: revisar", "s")
        if qwen:
            action("/plugin run calidad revisar mi archivo.py", "Revisión local ·", "s")
            assert "calcular_total" in c.before and DEFAULT in c.before, c.before
        action(
            "/plugin run calidad traducir mi archivo.py", "+# PENDIENTE: revisar", "s"
        )
        assert source.read_text() == original
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)

    install(binary)
    c = launch("1")
    try:
        action("/plugins", "calidad 1.0.0 · activo")
        action("/resume", "Propuestas recuperadas")
        action("/apply", "✓ Aplicado", "s")
        assert source.read_text() == original.replace("TODO:", "PENDIENTE:")
        action("/undo mi archivo.py", "✓ Deshecho", "s")
        assert source.read_text() == original
        action("/plugin disable calidad", "Desactivado")
        action("/plugin run calidad buscar mi archivo.py", "desactivado")
        action("/plugin remove calidad", "Retirado", "s")
        action("/plugins", "notas 1.0.0 · desactivado")
        assert "calidad 1.0.0" not in c.before
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("lab", type=Path)
    parser.add_argument("--qwen", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.lab.resolve()) as temp:
        trial(Path(temp), args.qwen)
    print("OK · instalación, permisos, reinicio, integración y reversión de plugins")
