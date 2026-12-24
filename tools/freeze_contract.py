"""Write down what series 10 promises to keep. Run once, when the series starts.

Later 10.x versions may add to it. tests/unit/test_contract.py fails if one of
these entries disappears, so do not run this again to make a failure go away.
"""

import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

PLACE = Path(__file__).resolve().parents[1] / "tests/contract"


def tables(db):
    names = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {
        name: [row[1] for row in db.execute(f"PRAGMA table_info({name})")]
        for name in sorted(row[0] for row in names)
    }


def current():
    from continuum_code.core.app import COMMANDS
    from continuum_code.integrations import editor
    from continuum_code.memory import session_schema
    from continuum_code.terminal import preferences

    return {
        "commands": sorted(COMMANDS),
        "editor_commands": sorted(editor.COMMANDS),
        "arguments": ["--version", "acp", "rollback"],
        "installer": ["--check", "--native", "--remove", "--rollback"],
        "environment": ["CONTINUUM_HOME", "CONTINUUM_OFFLINE", "PATCHDAWN_NO_UPDATE"],
        "ignore_files": [".agentignore", ".continuumignore", ".gitignore"],
        "database_version": session_schema.VERSION,
        "settings_version": preferences.VERSION,
        "settings": {k: list(v) for k, v in sorted(preferences.VALUES.items())},
    }


def fresh(root):
    """Create every table, also the ones that appear on first use."""
    import re

    from continuum_code.memory.storage import Store

    source = Path(__file__).resolve().parents[1] / "continuum_code"
    store = Store(root)
    with closing(store.db):
        for path in sorted(source.rglob("*.py")):
            for sql in re.findall(
                r"CREATE TABLE IF NOT EXISTS \w+\([^\"]+\)(?=\"|$)", path.read_text()
            ):
                store.db.execute(sql)
        store.db.commit()
        return tables(store.db)


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve() / "project"
        root.mkdir()
        os.environ["CONTINUUM_HOME"] = str(root.parent / "data")
        layout = fresh(root)
        path = root.parent / "data/sessions.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            script = "\n".join(db.iterdump())
    PLACE.mkdir(exist_ok=True)
    data = {**current(), "tables": layout}
    (PLACE / "series10.json").write_text(json.dumps(data, indent=1) + "\n")
    (PLACE / "series10.sql").write_text(script + "\n")


if __name__ == "__main__":
    main()
