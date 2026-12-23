"""Exercise the installed reviewers, including a real terminal interruption."""

import json
import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from install import SOURCE, install
from tests.acceptance.acceptance_local import choose_edit_mode, configure


def trial(folder):
    project = folder / "Tienda de prueba"
    project.mkdir()
    binary = folder / "bin/continuum"
    install(binary)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    source = project / "mi tienda.py"
    original = (SOURCE / "examples/tienda/tienda.py").read_text()
    source.write_text(original)
    cmd = "/agents run mi tienda.py | Precio y cantidad son enteros no negativos. El importe debe multiplicarlos. Usa el caso precio 8 y cantidad 3."
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf-8",
        timeout=15,
    )
    c.logfile_read = sys.stdout

    def authorize():
        c.sendline(cmd)
        c.expect_exact("[y/N] ")
        c.sendline("s")
        c.expect_exact("[1/2] Review")

    try:
        c.expect_exact("Project › ")
        c.sendline("2")
        c.expect_exact("Mode › ")
        c.sendline("3")
        c.expect_exact("❯ ")
        c.sendline("/read mi tienda.py")
        c.expect_exact("❯ ")
        authorize()
        c.expect_exact("[2/2] Test design", timeout=95)
        review = c.before.lower()
        assert (
            ("importe" in review or "precio + cantidad" in review)
            and ("sum" in review or "+" in review)
            and (
                "multipli" in review
                or "*" in review
                or (
                    "8+3=11" in review.replace(" ", "")
                    and "esperado: 24" in review
                    and "cumple el objetivo: no" in review
                )
            )
        ), review
        c.expect_exact("Completed · 2/2", timeout=95)
        assert "24" in c.before, c.before
        c.expect_exact("❯ ")
        c.sendline("/agents last")
        c.expect_exact("Previous analysis")
        c.expect_exact("Completed · 2/2")
        c.expect_exact("❯ ")
        authorize()
        c.expect(pexpect.TIMEOUT, timeout=0.25)
        c.sendcontrol("c")
        c.expect_exact("Cancelled · 0/2", timeout=4)
        assert "[2/2]" not in c.before
        c.expect_exact("❯ ")
        c.sendline("/history")
        c.expect_exact("Excerpt from mi tienda.py")
        c.expect_exact("❯ ")
        c.sendline("/diff")
        c.expect_exact("No pending proposals.")
        c.expect_exact("❯ ")
        assert source.read_text() == original
        # Create a known proposal without depending on a model to edit correctly.
        plugin = folder / "tienda.json"
        plugin.write_text(
            json.dumps(
                {
                    "api": 1,
                    "name": "tienda",
                    "version": "1.0.0",
                    "permissions": ["read", "propose"],
                    "commands": {
                        "fix": {
                            "type": "replace",
                            "before": "precio + cantidad",
                            "after": "precio * cantidad",
                        }
                    },
                }
            )
        )
        c.sendline("/workspace")
        c.expect_exact("Mode › ")
        choose_edit_mode(c)
        c.expect_exact("❯ ")
        for line, expected in [
            (f"/plugin install {plugin}", "Installed"),
            ("/plugin enable tienda", "Enabled"),
            (
                "/plugin run tienda fix mi tienda.py",
                "+    return precio * cantidad",
            ),
        ]:
            c.sendline(line)
            c.expect_exact("[y/N] ")
            c.sendline("s")
            c.expect_exact("❯ ")
            assert expected in c.before, c.before
        c.sendline(
            "/agents pending mi tienda.py | Precio y cantidad son enteros no negativos. Cita el return y comprueba el producto para 3 piezas de 8 pesos."
        )
        c.expect_exact("proposal · mi tienda.py")
        c.expect_exact("[y/N] ")
        c.sendline("s")
        c.expect_exact("❯ ", timeout=95)
        review, _, tests = c.before.partition("[2/2] Test design")
        assert "precio*cantidad" in review.replace(" ", ""), review
        assert "24" in review and "24.0" not in review, review
        assert "Completed · 2/2" in tests and "24" in tests, tests
        c.sendline("/diff")
        c.expect_exact("+    return precio * cantidad")
        c.expect_exact("❯ ")
        c.sendline("/exit")
        c.expect(pexpect.EOF)
        assert source.read_text() == original
    finally:
        c.close(force=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as temp:
        trial(Path(temp))
    print("OK · disk, proposal aislada, diseño de tests, cancelación y chat intacto")
