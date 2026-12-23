"""Exercise role selection, denied work, inference accounting and activity over a PTY."""

import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from continuum_code.models.providers import LOCAL
from install import install
from tests.acceptance.acceptance_local import DEFAULT, PROVIDER, configure


def exercise(folder, binary):
    project = folder / "project"
    project.mkdir()
    code = project / "fee.py"
    original = "def fee(count):\n    return count + 4\n"
    code.write_text(original)
    env = {**os.environ, "CONTINUUM_HOME": str(folder / "state"), "NO_COLOR": "1"}
    configure(env)
    with pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf8",
        timeout=100,
    ) as c:
        c.logfile_read = sys.stdout

        def reply(text, value):
            c.expect_exact(text)
            c.sendline(value)

        reply("Project › ", "2")
        reply("Mode › ", "3")
        reply("❯ ", "/route agents")
        reply("Local server [Enter to cancel] › ", str(list(LOCAL).index(PROVIDER) + 1))
        c.expect_exact("Model [Enter to cancel] › ")
        selected = re.search(
            r"(?m)^\s*(\d+)  " + re.escape(DEFAULT) + r"\s*$", c.before
        )
        assert selected, c.before
        c.sendline(selected[1])
        c.expect_exact("/agents · " + PROVIDER + " · " + DEFAULT)
        cmd = "/agents review fee.py | The fee must be four times count."
        reply("❯ ", cmd)
        reply("[y/N] ", "n")
        c.expect_exact("Cancelled before reading")
        reply("❯ ", "/resources")
        c.expect_exact("❯ ")
        assert "calls reserved" not in c.before
        c.sendline(cmd)
        reply("[y/N] ", "y")
        c.expect_exact("[1/1] Review")
        reply("❯ ", "/activity")
        c.expect_exact("approved → Review → Completed")
        c.expect_exact("declined")
        c.expect_exact("1/20 calls reserved")
        reply("❯ ", "/route agents reset")
        c.expect_exact("/agents · current model (local only)")
        reply("❯ ", "/exit")
        c.expect(pexpect.EOF)
    assert code.read_text() == original
    print("OK · local routing, denial, role trace, usage and reset")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve()) as tmp:
        folder = Path(tmp)
        if len(sys.argv) > 2:
            binary = Path(sys.argv[2]).resolve(strict=True)
        else:
            binary = folder / "bin/continuum"
            install(binary)
        exercise(folder, binary)
