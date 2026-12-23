"""Exercise a synthetic chat through the installed terminal with a real local model."""

import json
import os
import secrets
import shlex
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pexpect

from continuum_code.memory.context_window import Budget, active, condense
from continuum_code.memory.storage import Store
from continuum_code.terminal.terminal_ui import VERSION
from install import install
from tests.acceptance.acceptance_local import DEFAULT, configure


def trial(folder, binary):
    root = folder / "project"
    root.mkdir()
    state = folder / "state"
    env = {**os.environ, "CONTINUUM_HOME": str(state), "NO_COLOR": "1"}
    configure(env)
    code = "Magnolia-" + secrets.token_hex(3)
    history = [
        {"role": "user", "kind": "request", "content": "Keep all files unchanged."},
        {"role": "user", "kind": "request", "content": "The release label is " + code},
    ]
    for block in range(5):
        for i in range(40):
            history.append(
                {
                    "role": "user",
                    "kind": "request",
                    "content": f"Check item {block}-{i}",
                }
            )
            history.append(
                {"role": "assistant", "kind": "reply", "content": "OK. " * 90}
            )
        assert condense(history, Budget(), 3000)
    assert code not in str(active(history))
    with patch.dict(os.environ, CONTINUUM_HOME=str(state)):
        store = Store(root)
        with closing(store.db):
            store.save(history, {})

    def start():
        child = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(root),
            env=env,
            encoding="utf-8",
            timeout=100,
            dimensions=(48, 120),
        )
        child.expect_exact(VERSION)
        child.expect_exact("Project › ")
        child.sendline("2")
        child.expect_exact(DEFAULT)
        child.expect_exact("Mode › ")
        child.sendline("1")
        child.expect_exact("❯ ")
        return child

    def step(line):
        child.sendline(line)
        assert child.expect_exact(["❯ ", "[y/N] "]) == 0, child.before
        return child.before

    def finish(used_model=False):
        child.sendline("/exit")
        child.expect_exact(
            "Tokens · total" if used_model else "Tokens · no usage reported"
        )
        child.expect(pexpect.EOF)

    with start() as child:
        # Exercise pinning alone. A separate trial checks project-wide recall.
        assert "memory is off" in step("/memory off")
        step("/resume 1")
        assert code not in step("/context summary")
        assert "/history 2 · omitted" in step("/memory omitted")
        assert code in step("/memory search release")
        assert "Pinned /history 2" in step("/memory pin 2")
        finish()
    with start() as child:
        step("/resume 1")
        assert code in step("/memory pins")
        step("/plan")
        answer = step(
            "What is the exact release label from our earlier chat? Return the label only."
        )
        print("Local model answer", answer[-420:], flush=True)
        assert code in answer
        assert "Expanded summary" in step("/compact undo")
        assert code in step("/history 2")
        assert "Unpinned" in step("/memory unpin 2")
        finish(True)
    with closing(sqlite3.connect(state / "sessions.sqlite3")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        saved = json.loads(
            db.execute("SELECT history FROM chats WHERE id=1").fetchone()[0]
        )
        assert saved[len(history) - 1]["expanded"]
        assert all(a["content"] == b["content"] for a, b in zip(history, saved))
        assert any(
            code in item["content"] and item.get("kind") == "reply"
            for item in saved[len(history) :]
        )
    assert not list(root.iterdir())
    print("Verified local recall, restart, expansion and 402 original messages")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve(strict=True)) as tmp:
        folder = Path(tmp)
        binary = folder / "bin/continuum"
        install(binary)
        trial(folder, binary)
