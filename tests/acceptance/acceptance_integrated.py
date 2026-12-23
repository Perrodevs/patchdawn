"""One interactive local workflow in a temporary store. Never starts an MCP server."""

import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import pexpect

from continuum_code.terminal.terminal_ui import VERSION
from install import SOURCE, install
from tests.acceptance.acceptance_local import DEFAULT, configure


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
        c.expect_exact("Project › ")
        c.sendline("2")
        c.expect_exact(DEFAULT)
        c.expect_exact("Mode › ")
        c.sendline("1")
        c.expect_exact("❯ ")
        return c

    def step(command, *answers):
        c.sendline(command)
        for answer in answers:
            assert c.expect_exact(["[y/N] ", "❯ "]) == 0, c.before
            c.sendline(answer)
        assert c.expect_exact(["❯ ", "[y/N] "]) == 0, c.before
        return c.before

    c = launch()
    try:
        assert "Installed" in step("/plugin demo", "s")
        search = "/plugin run quality search tienda.py"
        assert "disabled" in step(search)
        assert "Enabled" in step("/plugin enable quality", "s")
        assert "Operation cancelled" in step(search, "n")
        assert "1 │ # TODO:" in step(search, "s")
        baseline = step("/test", "s")
        assert "failures=2" in baseline, baseline
        output = step(
            "/skill fix En tienda.py el importe debe multiplicar precio por cantidad. Conserva el comentario y la validación.",
            "s",
            "n",
        )
        assert "Original unchanged" in output, output
        diff = step("/diff")
        assert "+    return precio * cantidad" in diff, diff
        assert "OK · tests" in step("/history")
        assert "Pending · tienda.py" in step("/status")
        unchanged()
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    c = launch()
    try:
        assert "Proposals restored" in step("/resume")
        assert diff == step("/diff")
        assert "quality 1.0.0 · enabled" in step("/plugins")
        review = step(
            "/agents pending tienda.py | Precio y cantidad son enteros no negativos. Cita el return y comprueba el producto para 3 piezas de 8 pesos.",
            "s",
        )
        first, _, second = review.partition("[2/2] Test design")
        assert "precio*cantidad" in first.replace(" ", "") and "24" in first, first
        assert "Completed · 2/2" in second, second
        assert "Tests passed" in step("/test", "s")
        step("/apply", "n")
        unchanged()
        assert "✓ Applied" in step("/apply", "s")
        assert path.read_bytes() == before["tienda.py"].replace(
            b"precio + cantidad", b"precio * cantidad"
        )
        assert "No pending proposals" in step("/diff")
        assert step("/backups").count("tienda.py") == 1
        assert "Tests passed" in step("/test", "s")
        assert "✓ Undone" in step("/undo tienda.py", "s")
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
    print("OK · plugin, habilidad, restart, agentes, tests, integración y reversión")
