"""Opt-in end-to-end check with a local model and a disposable CLI project."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from continuum_code.models.providers import DEFAULT
from install import install


def trial(root, binary):
    project = root / "one"
    project.mkdir()
    other = root / "two"
    other.mkdir()
    file = project / "sample.py"
    source = "def square(n): return n*n\n"
    file.write_text(source)
    env = {
        "HOME": str(root),
        "PATH": os.environ["PATH"],
        "NO_COLOR": "1",
        "LANG": "en_US.UTF-8",
        "CONTINUUM_HOME": str(root / "state"),
    }

    def open_shell():
        child = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(project),
            env=env,
            encoding="utf8",
            timeout=60,
        )
        child.logfile_read = sys.stdout
        child.expect_exact("Project › ")
        child.sendline("2")
        child.expect_exact("Mode › ")
        child.sendline("1")
        child.expect_exact("❯ ")
        return child

    def command(text, expected, *answers):
        child.sendline(text)
        for answer in answers:
            child.expect_exact("[y/N] ")
            child.sendline(answer)
        child.expect_exact("❯ ")
        assert expected in child.before, (text, child.before)

    with open_shell() as child:
        command(f"/workspace add lib {other}", "lib", "y")
        command("/nodes add studio http://127.0.0.1:1234/v1 stream=off", "Registered")
        command("/nodes status studio", "", "n")
        command("/nodes connect studio " + DEFAULT, "Selected", "y")
        command("/benchmark", "verified reply", "y", "y")
        command("/monitor", "tokens/s")
        command(
            "/fleet add reviewer | sample.py | Describe the output for n=2", "Queued"
        )
        command("/fleet run", "retained", "n")
        child.sendline("/exit")
        child.expect(pexpect.EOF)
    with open_shell() as child:
        command("/workspace list", "lib")
        command("/nodes", "studio")
        command("/fleet list", "queued")
        command("/fleet run", "Originals unchanged", "y")
        command("/fleet list", "done")
        command("/router local-only", "local-only")
        command("/nodes models studio", "blocked")
        child.sendline("/exit")
        child.expect(pexpect.EOF)
    assert (
        file.read_text() == source
        and list(project.iterdir()) == [file]
        and not list(other.iterdir())
    )
    print(
        "OK · distributed CLI · restart, denial, live local reviewer and unchanged projects"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        if len(sys.argv) > 1:
            binary = Path(sys.argv[1]).resolve(strict=True)
        else:
            binary = root / "bin" / "continuum"
            install(binary)
        trial(root, binary)
