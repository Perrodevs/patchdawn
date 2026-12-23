"""macOS PTY acceptance. Only run a generated unittest inside the disposable lab."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from continuum_code.terminal.preferences import read
from install import install


def trial(folder, binary):
    project = folder / "scene"
    project.mkdir()
    fixture = project / "test_scene.py"
    text = """import time
import unittest

class Wait(unittest.TestCase):
    def test_delay(self):
        time.sleep(0.45)
"""
    fixture.write_text(text)
    env = {
        **os.environ,
        "TERM": "xterm-256color",
        "CONTINUUM_HOME": str(folder / "state"),
        "NO_COLOR": "",
    }
    env.pop("CONTINUUM_SIMPLE", None)
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        env=env,
        cwd=str(project),
        dimensions=(49, 165),
        timeout=8,
        encoding="utf-8",
    )

    def seen(pattern):
        c.expect_exact(pattern)
        print(pattern, flush=True)

    try:
        seen("Project › ")
        assert "\x1b[?1049h" in c.before and "\x1b[48;" not in c.before
        c.sendline("2")
        seen("Mode › ")
        assert "TON 618" not in c.before and "\x1b[48;" not in c.before
        c.sendline("1")
        seen("[ TON 618 ]")
        seen("Type a message")
        c.send("\x07")
        seen("SETTINGS   /   General")
        c.send("\t")
        seen("SETTINGS   /   Appearance")
        c.send("\x1b[Z")
        seen("SETTINGS   /   General")
        c.send("/stars ")
        seen("Find / stars")
        seen("Saved")
        assert read(folder / "state/settings.json") == {"stars": False}
        c.setwinsize(13, 38)
        seen("Enlarge terminal")
        c.setwinsize(38, 144)
        seen("Find / stars")
        c.send("\x1b")
        seen("SETTINGS   /   General")
        c.send("\x1b")
        seen("Type a message")
        c.sendline("/status")
        seen("text files")
        c.sendline("/settings")
        seen("SETTINGS")
        c.send("\x1b")
        seen("text files")
        c.sendline("/permissions")
        seen("Ask for approval")
        seen("Approve for me")
        seen("Full access")
        seen("Mode › ")
        c.sendline("2")
        seen("WAITING FOR APPROVAL")
        seen("[y/N]")
        c.sendline("n")
        seen("/ isolated")
        c.sendline("/permissions")
        seen("Mode › ")
        c.send("\x1b[B")
        seen("› 2  Approve for me")
        c.sendline("")
        seen("[y/N]")
        c.sendline("y")
        seen("direct / auto")
        c.sendline("/permissions")
        seen("PERMISSIONS  /  auto")
        c.setwinsize(15, 40)
        seen("Mode › ")
        c.send("\x1b")
        c.setwinsize(38, 144)
        seen("direct / auto")
        c.sendline("/permissions full")
        seen("Full project access")
        seen("[y/N]")
        c.sendline("y")
        seen("direct / full project")
        c.sendline("/permissions ask")
        seen("/ isolated")
        c.sendline("/test")
        seen("WAITING FOR APPROVAL")
        seen("[y/N]")
        c.sendline("y")
        seen("EXECUTING")
        seen("Test suite")
        seen("SUCCESS")
        seen("Tests passed")
        c.sendline("/theme invalid")
        seen("ERROR")
        seen("Use /theme with one of these.")
        seen("TON 618")
        c.sendline("/settings")
        seen("SETTINGS")
        c.send("\x1b")
        seen("Tests passed")
        c.sendline("/exit")
        seen("\x1b[?1049l")
        seen("Tokens")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    assert c.exitstatus == 0
    assert list(project.iterdir()) == [fixture] and fixture.read_text() == text
    print(
        "Verified scene, settings, resize, denial, execution, success, error, transcript and restoration."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve(strict=True)) as tmp:
        folder = Path(tmp)
        if len(sys.argv) > 2:
            binary = Path(sys.argv[2]).resolve(strict=True)
        else:
            binary = folder / "bin/continuum"
            install(binary)
        trial(folder, binary)
