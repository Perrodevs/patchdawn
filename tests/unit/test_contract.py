"""Series 10 may add things. It may not take away what people already use."""

import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory import session_schema
from continuum_code.terminal import preferences
from tools import freeze_contract

ROOT = Path(__file__).resolve().parents[2]
PROMISE = json.loads((ROOT / "tests/contract/series10.json").read_text())


class Contract(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = base / "data"
        self.data.mkdir(mode=0o700)
        self.root = base / "project"
        self.root.mkdir()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.data)))

    def test_nothing_promised_is_missing(self):
        now = freeze_contract.current()
        for key in ("commands", "editor_commands", "environment", "ignore_files"):
            self.assertLessEqual(set(PROMISE[key]), set(now[key]), key)
        for name, values in PROMISE["settings"].items():
            self.assertLessEqual(set(values), set(now["settings"][name]), name)

    def test_older_windows_can_still_open_the_data(self):
        """A higher number would lock out every other 10.x version."""
        self.assertEqual(session_schema.VERSION, PROMISE["database_version"])
        self.assertEqual(preferences.VERSION, PROMISE["settings_version"])

    def test_data_from_the_first_version_opens_and_survives(self):
        path = self.data / "sessions.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            db.executescript((ROOT / "tests/contract/series10.sql").read_text())
            db.execute(f"PRAGMA user_version={PROMISE['database_version']}")
            key = app.Store.identity(self.root)
            history = [{"role": "user", "content": "Hello", "kind": "request"}]
            db.execute(
                "INSERT INTO chats(id,project,updated,history,pending,revision) VALUES(7,?,1,?,'{}',0)",
                (key, json.dumps(history)),
            )
            db.execute("INSERT INTO inference_nodes VALUES('n','{}')")
            db.commit()
        path.chmod(0o600)
        settings = {"version": 10, "values": {"theme": "Milky Way", "attempts": 2}}
        (self.data / "settings.json").write_text(json.dumps(settings))
        session = app.Session(self.root)
        self.addCleanup(session.store.db.close)
        with redirect_stdout(io.StringIO()):
            session.command("/resume 7")
        self.assertEqual(session.history[0]["content"], "Hello")
        self.assertEqual(session.preferences.options["attempts"], 2)

    def test_tables_keep_their_columns(self):
        """Older versions insert by position, so one more column breaks them."""
        found = freeze_contract.fresh(self.root)
        for name, columns in PROMISE["tables"].items():
            self.assertEqual(found[name], columns, name)

    def test_words_after_the_command(self):
        texts = {
            "arguments": (ROOT / "continuum_code/__main__.py").read_text(),
            "installer": (ROOT / "install.py").read_text(),
        }
        for key, text in texts.items():
            for word in PROMISE[key]:
                self.assertRegex(text, re.escape(f'"{word}"'))
        out = subprocess.run(
            [sys.executable, "-B", "-m", "continuum_code", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertRegex(out, r"^PatchDawn \d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
