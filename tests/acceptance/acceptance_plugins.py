"""Verify local plugins in a disposable interactive installation, optionally with Qwen."""

import argparse
import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from install import SOURCE, install
from tests.acceptance.acceptance_local import DEFAULT, configure


def trial(folder, qwen):
    project = folder / "Mi proyecto"
    project.mkdir()
    binary = folder / "bin/continuum"
    install(binary)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    source = project / "mi archivo.py"
    original = "# TODO: review\ndef calcular_total(precio, unidades):\n    return precio * unidades\n"
    source.write_text(original)
    example = SOURCE / "examples/plugins/notes.json"

    def launch(mode):
        c = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf-8",
            timeout=15,
        )
        c.logfile_read = sys.stdout
        c.expect_exact("Project › ")
        c.sendline("2")
        c.expect_exact("Mode › ")
        c.sendline(mode)
        if mode == "2":
            c.expect_exact("[y/N] ")
            c.sendline("s")
        c.expect_exact("❯ ")
        return c

    def action(line, expected, confirm=None):
        c.sendline(line)
        if confirm:
            c.expect_exact("[y/N] ")
            c.sendline(confirm)
        c.expect_exact("❯ ", timeout=125 if "review" in line else 15)
        assert expected in c.before, c.before

    c = launch("2")
    try:
        action("/plugin install " + str(example), "Installed", "s")
        action("/plugin demo", "Installed", "s")
        action("/plugin run quality search mi archivo.py", "disabled")
        action("/plugin enable quality", "Enabled", "s")
        action("/plugin run quality search mi archivo.py", "Operation cancelled", "n")
        action("/plugin run quality search mi archivo.py", "1 │ # TODO: review", "s")
        if qwen:
            action("/plugin run quality review mi archivo.py", "Local review ·", "s")
            assert "calcular_total" in c.before and DEFAULT in c.before, c.before
        action("/plugin run quality translate mi archivo.py", "+# TO DO: review", "s")
        assert source.read_text() == original
        c.sendline("/exit")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)

    install(binary)
    c = launch("1")
    try:
        action("/plugins", "quality 1.0.0 · enabled")
        action("/resume", "Proposals restored")
        action("/apply", "✓ Applied", "s")
        assert source.read_text() == original.replace("TODO:", "TO DO:")
        action("/undo mi archivo.py", "✓ Undone", "s")
        assert source.read_text() == original
        action("/plugin disable quality", "Disabled")
        action("/plugin run quality search mi archivo.py", "disabled")
        action("/plugin remove quality", "Removed", "s")
        action("/plugins", "notes 1.0.0 · disabled")
        assert "quality 1.0.0" not in c.before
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
    print("OK · plugin installation, permissions, restart, apply and undo")
