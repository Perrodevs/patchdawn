"""Drive real working prompts against a local model in an isolated pseudo-terminal."""

import os
import shlex
import signal
import sys
import tempfile
from pathlib import Path

import pexpect

from install import install
from tests.acceptance.acceptance_local import configure


def trial(folder):
    root = folder / "project"
    root.mkdir()
    env = {
        **os.environ,
        "CONTINUUM_HOME": str(folder / "state"),
        "TERM": "xterm-256color",
        "NO_COLOR": "",
    }
    env.pop("CONTINUUM_SIMPLE", None)
    configure(env)
    binary = folder / "bin/continuum"
    install(binary)

    def start():
        child = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(root),
            env=env,
            encoding="utf-8",
            timeout=90,
            dimensions=(40, 112),
        )
        child.linesep = "\r"  # Simulate Return. LF inserts a line break.
        child.expect_exact("Project › ")
        child.sendline("2")
        child.expect_exact("Mode › ")
        child.sendline("1")
        child.expect_exact("Type a message")
        return child

    with start() as child:
        for command, label in (
            ("/pause", "Task 1 paused"),
            ("/cancel", "Task 2 cancelled"),
        ):
            child.sendline(
                "Explain the main differences between a list and a set in five sentences."
            )
            child.expect_exact("Working")
            child.send(command + "\r")
            child.expect_exact(label, timeout=8)
            child.expect_exact("Type a message")
            print(label, flush=True)
        child.sendline("Explain binary search in two sentences.")
        child.expect_exact("Working")
        child.kill(signal.SIGKILL)
        child.expect(pexpect.EOF)
    with start() as child:
        child.sendline("/tasks")
        for label in ["3 · interrupted", "2 · cancelled", "1 · paused"]:
            child.expect_exact(label)
        child.expect_exact("Type a message")
        print("Recovery after SIGKILL OK", flush=True)
        for number in ("3", "1"):
            child.sendline("/continue " + number)
            child.expect_exact("Working")
            child.expect_exact("Message · ")
            child.expect_exact("Type a message")
            print("Local response restored", number, flush=True)
        child.sendline("/tasks")
        for label in ["3 · completed", "2 · cancelled", "1 · completed"]:
            child.expect_exact(label)
        child.expect_exact("Type a message")
        child.sendline("/exit")
        child.expect_exact("Tokens · total")
        child.expect(pexpect.EOF)
    assert not list(root.iterdir())


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        dir=Path(sys.argv[1]).resolve(strict=True)
    ) as temp:
        trial(Path(temp))
