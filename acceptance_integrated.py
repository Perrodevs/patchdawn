"""One interactive local workflow in a temporary store. Never starts an MCP server."""

import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import pexpect

from acceptance_local import DEFAULT, configure
from install import SOURCE, install
from terminal_ui import VERSION


def trial(folder, binary):
    project = folder / "Tienda temporal"
    shutil.copytree(SOURCE / "examples/tienda", project)
    path = project / "tienda.py"
    path.write_text("# TODO: comprobar el importe\n" + path.read_text())
    before = {p.name: p.read_bytes() for p in project.iterdir() if p.is_file()}
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)

    def unchanged():
        assert {
            p.name: p.read_bytes() for p in project.iterdir() if p.is_file()
        } == before

    def launch():
        c = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=130,
        )
        c.logfile_read = sys.stdout
        c.expect_exact(VERSION)
        c.expect_exact("Proyecto › ")
        c.sendline("2")
        c.expect_exact(DEFAULT)
        c.expect_exact("Modo › ")
        c.sendline("1")
        c.expect_exact("❯ ")
        return c

    def step(command, *answers):
        c.sendline(command)
        for answer in answers:
            assert c.expect_exact(["[s/N] ", "❯ "]) == 0, c.before
            c.sendline(answer)
        assert c.expect_exact(["❯ ", "[s/N] "]) == 0, c.before
        return c.before

    c = launch()
    try:
        assert "Instalado" in step("/plugin demo", "s")
        search = "/plugin run calidad buscar tienda.py"
        assert "desactivado" in step(search)
        assert "Activo" in step("/plugin enable calidad", "s")
        assert "Operación cancelada" in step(search, "n")
        assert "1 │ # TODO:" in step(search, "s")
        baseline = step("/test", "s")
        assert "failures=2" in baseline, baseline
        output = step(
            "/skill corregir En tienda.py el importe debe multiplicar precio por cantidad. Conserva el comentario y la validación.",
            "s",
            "n",
        )
        assert "Original intacto" in output, output
        diff = step("/diff")
        assert "+    return precio * cantidad" in diff, diff
        assert "OK · pruebas" in step("/history")
        assert "Pendiente · tienda.py" in step("/status")
        unchanged()
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    c = launch()
    try:
        assert "Propuestas recuperadas" in step("/resume")
        assert diff == step("/diff")
        assert "calidad 1.0.0 · activo" in step("/plugins")
        review = step(
            "/agents pending tienda.py | Precio y cantidad son enteros no negativos. Cita el return y comprueba el producto para 3 piezas de 8 pesos.",
            "s",
        )
        first, _, second = review.partition("[2/2] Diseño de pruebas")
        assert "precio*cantidad" in first.replace(" ", "") and "24" in first, first
        assert "Completado · 2/2" in second, second
        assert "Pruebas superadas" in step("/test", "s")
        step("/apply", "n")
        unchanged()
        assert "✓ Aplicado" in step("/apply", "s")
        assert path.read_bytes() == before["tienda.py"].replace(
            b"precio + cantidad", b"precio * cantidad"
        )
        assert "Sin propuestas" in step("/diff")
        assert step("/backups").count("tienda.py") == 1
        assert "Pruebas superadas" in step("/test", "s")
        assert "✓ Deshecho" in step("/undo tienda.py", "s")
        assert "tienda.py" not in step("/backups")
        unchanged()
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as temp:
        folder = Path(temp)
        binary = folder / "bin/continuum"
        install(binary)
        trial(folder, binary)
    print("OK · plugin, habilidad, reinicio, agentes, pruebas, integración y reversión")
