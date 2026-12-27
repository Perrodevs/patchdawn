"""Exercise the real keyboard picker with synthetic conversations and no inference."""

import os
import shlex
import sys
import tempfile
from pathlib import Path

import pexpect

from continuum_code.memory.storage import Store
from install import install


def trial(folder, binary):
    state = folder / "estado"
    os.environ["CONTINUUM_HOME"] = str(state)
    project = folder / "Test project"
    project.mkdir()
    original = project / "precio.py"
    original.write_text("precio = 0\n")
    for index in range(25):
        store = Store(project)
        store.save(
            [
                {
                    "role": "user",
                    "content": f"Arreglar importe {index}",
                    "kind": "request",
                }
            ],
            {"precio.py": ["precio = 0\n", "precio = 5\n"]} if index == 1 else {},
            title=f"Session {index}",
        )
        store.db.close()
    env = {
        **os.environ,
        "TERM": "xterm-256color",
        "NO_COLOR": "",
        "CONTINUUM_REDUCE_MOTION": "1",
    }
    env.pop("CONTINUUM_SIMPLE", None)
    c = pexpect.spawn(
        shlex.quote(str(binary)),
        cwd=str(project),
        env=env,
        encoding="utf-8",
        timeout=12,
        dimensions=(32, 90),
    )
    see = c.expect_exact
    try:
        see("Project › ")
        c.sendline("2")
        see("Mode › ")
        c.sendline("1")
        see("Type a message")
        c.send("/tema")
        see("› /theme")
        see("Enter to fill")
        c.send("\r")
        see("Enter to run")
        c.send("\x15/help all\r")
        see("Conversations")
        see("Space to continue")
        c.send("\033")
        see("Back to chat.")
        see("Type a message")
        c.send("/history\r")
        see("This chat has no messages yet.")
        see("/resume 25")
        see("Type a message")
        c.send("/")
        see("› /chats")
        c.send("\r")
        see("Type a title or words you wrote")
        see("› #25 ")
        c.send("unmatched")
        see("No matches")
        c.send("\x15")
        see("› #25 ")
        c.send("\033[6~")
        see("› #15 ")
        c.send("\033[B")
        see("› #14 ")
        c.setwinsize(17, 48)
        see("Tab pending")
        c.setwinsize(17, 34)
        see("Tab filter")
        c.send("\033")
        see("Type a message")
        c.sendline("/chats importe")
        see("Search › importe")
        c.send("\t")
        see("Pending chats")
        see("› #2 ")
        c.send("\r")
        see("Proposals restored")
        see("Type a message")
        c.sendline("/chats")
        see("› #25 ")
        c.send("\r")
        see("Use /pause")
        see("Type a message")
        c.sendline("/pause")
        see("Session paused")
        see("Type a message")
        c.sendline("/chats")
        see("› #2 ")
        c.send("\033[200~session 23\r\033[201~")
        see("› #24 ")
        c.send("\r")
        see("Session 24 ·")
        see("Type a message")
        c.sendline("/rename")
        see("Chat name")
        c.sendline("Astronomía")
        see("Session 24 · Astronomía")
        c.sendline("/chats astronomia")
        see("› #24 ")
        c.send("\033")
        see("Type a message")
        c.sendline("/exit")
        see("/resume 24")
        c.expect(pexpect.EOF)
    finally:
        c.close(force=True)
    store = Store(project)
    try:
        assert len(store.chat_rows()) == 25
        assert store.load(2)[1] == {"precio.py": ["precio = 0\n", "precio = 5\n"]}
        assert original.read_text() == "precio = 0\n"
    finally:
        store.db.close()
    print("OK · 25 chats, keyboard, paging, resize, filters, paste, pause and recovery")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        if len(sys.argv) > 1:
            executable = Path(sys.argv[1]).resolve(strict=True)
        else:
            executable = root / "continuum"
            install(executable)
        trial(root, executable)
