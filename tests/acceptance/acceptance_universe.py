"""Drive a disposable native CLI through scroll, reviews, signals and resize."""

import os
import signal
import sys
import tempfile
import termios
from pathlib import Path
from unittest.mock import patch

import pexpect

from continuum_code.memory.storage import Store
from install import install


def seed(work, private):
    work.mkdir()
    (work / "sample.py").write_text("before = 1\n")
    with patch.dict(os.environ, CONTINUUM_HOME=str(private)):
        store = Store(work)
        history = []
        for i in range(90):
            history.extend(
                [
                    {"role": "user", "kind": "request", "content": f"Question {i:03d}"},
                    {
                        "role": "assistant",
                        "kind": "reply",
                        "content": f"Code {i:03d}\n    answer = {i}",
                    },
                ]
            )
        store.save(history, {"sample.py": ["before = 1\n", "after = 2\n"]})
        store.db.close()


def trial(folder, binary):
    work, private = folder / "work", folder / "private"
    seed(work, private)
    env = {
        **os.environ,
        "TERM": "xterm-256color",
        "NO_COLOR": "",
        "CONTINUUM_HOME": str(private),
    }
    env.pop("CONTINUUM_SIMPLE", None)
    for interrupt in (False, True):
        child = pexpect.spawn(
            "/bin/sh",
            [
                "-c",
                # dash also receives the terminal SIGINT in this non-interactive
                # shell. Catch it here while leaving the child disposition intact.
                """trap ':' INT
echo SHELL_START
read ready
/bin/sh -c 'echo APP_PID=$$; exec "$1"' trial "$1"
code=$?
echo SHELL_BACK
read token
echo "read-$token"
read finish
exit "$code" """,
                "trial",
                str(binary),
            ],
            env=env,
            cwd=str(work),
            encoding="utf-8",
            dimensions=(35, 160),
            timeout=6,
        )
        try:

            def seen(token, child=child):
                child.expect_exact(token)
                assert "\x1b[3J" not in child.before
                print(token, flush=True)

            seen("SHELL_START")
            initial = termios.tcgetattr(child.child_fd)
            child.sendline("")
            child.expect(r"APP_PID=([0-9]+)\r\n")
            pid = int(child.match.group(1))
            seen("Project › ")
            assert (
                child.before.count("\x1b[?1049h") == 1 and "TON 618" not in child.before
            )
            child.sendline("2")
            seen("Mode › ")
            assert "TON 618" not in child.before
            child.sendline("1")
            seen("Type a message")
            if interrupt:
                os.kill(pid, signal.SIGTERM)
            else:
                child.sendline("/resume 1")
                seen("Proposals restored")
                child.send("\x1b[5~")
                seen("25 lines up")
                child.send("\x1b[<64;4;5M")
                seen("28 lines up")
                child.send("\x1b[<65;4;5M")
                seen("25 lines up")
                child.send("\x1b[1;5H")
                seen("Question 000")
                seen("    answer = 0")
                child.send("\x1b[1;5F")
                seen("Code 089")
                child.sendline("/diff sample.py")
                seen("-before = 1")
                seen("+after = 2")
                child.setwinsize(69, 262)
                seen("Code 089")
                seen("\x1b[69;1H")
                child.setwinsize(8, 20)
                seen("Enlarge terminal")
                child.setwinsize(36, 132)
                seen("+after = 2")
                child.sendline("/settings")
                seen("SETTINGS")
                child.send("\t")
                seen("Persistent Universe")
                child.send("/scale")
                seen("Find / scale")
                seen("Conversation preview")
                child.send("\x1b")
                seen("SETTINGS   /   Appearance")
                child.send("\x1b")
                seen("+after = 2")
                child.sendcontrol("c")
                seen("CANCELLED")
                seen("Cancelled.")
                child.sendcontrol("d")
            seen("\x1b[?1049l")
            assert "\x1b[?1006l\x1b[?1000l" in child.before
            assert "\x1b[?25h" in child.before
            seen("SHELL_BACK")
            child.sendline("restored")
            seen("read-restored")
            assert termios.tcgetattr(child.child_fd) == initial
            child.sendline("")
            child.expect(pexpect.EOF)
        finally:
            child.close(force=True)
        assert child.exitstatus == (143 if interrupt else 0), child.exitstatus
    assert (work / "sample.py").read_text() == "before = 1\n"
    print(
        "Verified scroll, code, diff, resize, modal, Ctrl+C, EOF, SIGTERM and tty flags."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve(strict=True)) as tmp:
        root = Path(tmp)
        if len(sys.argv) > 2:
            binary = Path(sys.argv[2]).resolve(strict=True)
        else:
            binary = root / "bin/continuum"
            install(binary)
        trial(root, binary)
