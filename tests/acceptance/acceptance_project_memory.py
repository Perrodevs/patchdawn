"""Exercise cross-chat recall and conflict resolution through a local interactive CLI."""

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

from continuum_code.memory.storage import Store
from continuum_code.terminal.terminal_ui import VERSION
from install import install
from tests.acceptance.acceptance_local import DEFAULT, configure


def trial(folder, binary):
    root = folder / "project"
    other = folder / "other"
    root.mkdir()
    other.mkdir()
    state = folder / "state"
    env = {**os.environ, "CONTINUUM_HOME": str(state), "NO_COLOR": "1"}
    configure(env)
    first = "Iris-" + secrets.token_hex(4)
    second = "Maple-" + secrets.token_hex(4)
    history = [
        {
            "role": "user",
            "kind": "request",
            "content": "Decision: deployment label = " + first,
        },
        {
            "role": "assistant",
            "kind": "reply",
            "content": "Decision: deployment label = Untrusted",
        },
        {
            "role": "user",
            "kind": "context",
            "content": "Decision: deployment label = Ignored",
        },
    ]
    with patch.dict(os.environ, CONTINUUM_HOME=str(state)):
        store = Store(root)
        with closing(store.db):
            store.save(history, {})
            before = tuple(
                store.db.execute("SELECT * FROM chats WHERE id=1").fetchone()
            )

    def start(path):
        child = pexpect.spawn(
            shlex.quote(str(binary)),
            cwd=str(path),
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
        child.sendline("3")
        child.expect_exact("❯ ")
        return child

    def step(line):
        child.sendline(line)
        assert child.expect_exact(["❯ ", "[y/N] "]) == 0, child.before
        return child.before

    def finish():
        child.sendline("/exit")
        child.expect(pexpect.EOF)

    def check_reply(expected, excluded):
        with closing(sqlite3.connect(state / "sessions.sqlite3")) as db:
            chat, saved = db.execute(
                "SELECT id,history FROM chats ORDER BY id DESC LIMIT 1"
            ).fetchone()
            items = json.loads(saved)
            assert (
                chat != 1 and len([r for r in items if r.get("kind") == "request"]) == 1
            )
            reply = [r["content"] for r in items if r.get("kind") == "reply"][-1]
            assert (
                expected in reply and excluded not in reply and "Untrusted" not in reply
            ), reply
            assert expected not in str([r for r in items if r["role"] == "user"])
            print(f"Local model · fresh chat {chat} · matched {expected}", flush=True)

    with start(root) as child:
        assert "deployment label" in step("/memory alias 1 = nombre de entrega")
        finish()
    with start(root) as child:
        preview = step("/memory recall ¿Cuál es el nombre de entrega?")
        assert "project alias" in preview and first in preview, preview
        if os.environ.get("CONTINUUM_TEST_EMBEDDINGS") == "1":
            for answer in ("n", "y"):
                child.sendline("/memory semantic What identifier should we ship?")
                child.expect_exact("[y/N] ")
                assert first not in child.before and "deployment label" in child.before
                child.sendline(answer)
                child.expect_exact("❯ ")
                if answer == "n":
                    assert "Nothing sent" in child.before, child.before
                else:
                    assert "similarity " in child.before and first in child.before, (
                        child.before
                    )
            print(
                "Verified similarity preview in LM Studio and declined path.",
                flush=True,
            )
        result = step("What is our exact deployment label? Reply with only the label.")
        assert "chat 1 /history 1" in result, result
        finish()
    check_reply(first, second)
    with start(root) as child:
        result = step("Decisión: etiqueta de despliegue = " + second)
        assert "Conflicting" in result and first in result and second in result, result
        assert "Querying" not in result
        result = step("What is our deployment label?")
        assert "paused" in result and "Querying" not in result, result
        assert "Kept #2" in step("/memory resolve 2")
        finish()
    with start(root) as child:
        result = step(
            "¿Cuál es la etiqueta de despliegue exacta? Responde solo con la etiqueta."
        )
        assert "Project memory" in result, result
        finish()
    check_reply(second, first)
    with start(other) as child:
        result = step("/memory project")
        assert (
            "0 decisions" in result and first not in result and second not in result
        ), result
        finish()
    with closing(sqlite3.connect(state / "sessions.sqlite3")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT * FROM chats WHERE id=1").fetchone() == before
    assert not list(root.iterdir()) and not list(other.iterdir())
    print(
        "Verified cross-chat recall, dispute, resolution, restart, folder isolation and original chat."
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=Path(sys.argv[1]).resolve(strict=True)) as tmp:
        folder = Path(tmp)
        binary = folder / "bin/continuum"
        install(binary)
        trial(folder, binary)
