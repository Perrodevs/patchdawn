"""Local SQLite session store. The database never lives inside the working copy."""

import fcntl
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from workspace import clean, read, validate, write


def home():
    p = Path(
        os.environ.get("CONTINUUM_HOME", Path.home() / ".local/share/continuum-code")
    ).expanduser()
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (
        not p.is_dir()
        or p.is_symlink()
        or p.stat().st_uid != os.getuid()
        or p.stat().st_mode & 0o077
    ):
        raise ValueError("El directorio de sesiones debe ser privado (700).")
    return p


class Store:
    def __init__(self, root):
        self.root = root
        info = root.stat()
        self.key = json.dumps([str(root), info.st_dev, info.st_ino])
        self.db = sqlite3.connect(home() / "sessions.sqlite3", timeout=3)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 2:
            raise ValueError("Esta base de datos requiere una versión más reciente.")
        if version < 1:
            self.db.executescript("""
            BEGIN;
            CREATE TABLE chats(id INTEGER PRIMARY KEY, project TEXT, updated REAL, history TEXT, pending TEXT);
            CREATE INDEX project_chats ON chats(project,updated);
            PRAGMA user_version=1;
            COMMIT;""")
        if version < 2:
            self.db.executescript("""
            BEGIN;
            ALTER TABLE chats ADD COLUMN revision INTEGER NOT NULL DEFAULT 0;
            CREATE TABLE changes(id INTEGER PRIMARY KEY, project TEXT, chat INTEGER, name TEXT,
                  old TEXT, new TEXT, state TEXT, target INTEGER);
            CREATE INDEX project_changes ON changes(project,state);
            PRAGMA user_version=2;
            COMMIT;""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS skills(
                name TEXT PRIMARY KEY, prompt TEXT NOT NULL,
                editable INTEGER NOT NULL CHECK(editable IN (0,1)))""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS plugins(
                project TEXT NOT NULL, name TEXT NOT NULL, manifest TEXT NOT NULL,
                source TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0
                CHECK(enabled IN (0,1)), PRIMARY KEY(project,name))""")
        self.id = None
        self.rev = 0
        with self.exclusive():
            self.recover()

    @contextmanager
    def exclusive(self):
        # Coordinate short filesystem operations, never block while waiting for a model.
        with (home() / "writes.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            info = self.root.stat()
            if json.dumps([str(self.root), info.st_dev, info.st_ino]) != self.key:
                raise ValueError(
                    "La carpeta fue sustituida. Vuelve a elegir el proyecto."
                )
            yield

    def check_revision(self):
        if self.id is None:
            return
        row = self.db.execute(
            "SELECT revision FROM chats WHERE id=? AND project=?", (self.id, self.key)
        ).fetchone()
        if not row or row["revision"] != self.rev:
            raise ValueError("Otra terminal actualizó la sesión. Revisión bloqueada.")

    def sessions(self):
        return self.db.execute(
            "SELECT id,updated,history,pending FROM chats WHERE project=? ORDER BY updated DESC LIMIT 20",
            (self.key,),
        ).fetchall()

    def load(self, number):
        row = self.db.execute(
            "SELECT * FROM chats WHERE project=? AND id=?", (self.key, number)
        ).fetchone()
        if row is None:
            raise ValueError("Sesión no encontrada en este proyecto.")
        self.id = row["id"]
        self.rev = row["revision"]
        return json.loads(row["history"]), json.loads(row["pending"])

    def save(self, history, pending):
        if not history and not pending and self.id is None:
            return
        args = (
            time.time(),
            json.dumps(history, ensure_ascii=False),
            json.dumps(pending, ensure_ascii=False),
        )
        with self.db:
            if self.id is None:
                self.id = self.db.execute(
                    "INSERT INTO chats(updated,history,pending,project) VALUES(?,?,?,?)",
                    (*args, self.key),
                ).lastrowid
                self.rev = 0
            else:
                if not self.db.execute(
                    "UPDATE chats SET updated=?, history=?, pending=?, revision=revision+1 WHERE id=? AND revision=?",
                    (*args, self.id, self.rev),
                ).rowcount:
                    raise ValueError(
                        "Otra terminal actualizó la sesión. Usa /new o /resume."
                    )
                self.rev += 1

    def active(self):
        return self.db.execute(
            "SELECT * FROM changes WHERE project=? AND state='applied' ORDER BY id DESC",
            (self.key,),
        ).fetchall()

    def finish(self, number, state, target):
        with self.db:
            if state == "applied" and target is not None:
                self.db.execute(
                    "UPDATE changes SET state='undone' WHERE project=? AND id=?",
                    (self.key, target),
                )
                state = "reverted"
            self.db.execute("UPDATE changes SET state=? WHERE id=?", (state, number))

    def recover(self):
        for row in self.db.execute(
            "SELECT * FROM changes WHERE project=? AND state='writing'", (self.key,)
        ).fetchall():
            try:
                text = read(self.root, row["name"])
            except FileNotFoundError:
                text = None
            except (OSError, ValueError):
                text = object()
            state = (
                "applied"
                if text == row["new"]
                else "cancelled"
                if text == row["old"]
                else "conflict"
            )
            self.finish(row["id"], state, row["target"])
            print("  Recuperación sin repetir escrituras ·", clean(row["name"]), state)

    def commit(self, name, old, new, target=None):
        with self.exclusive():
            self.recover()
            self._commit(name, old, new, target)

    def _commit(self, name, old, new, target):
        if new is None:
            original = self.db.execute(
                "SELECT name,new FROM changes WHERE id=? AND project=? AND old IS NULL AND state='applied'",
                (target, self.key),
            ).fetchone()
            if not original or tuple(original) != (name, old):
                raise ValueError(
                    "Solo se puede retirar una creación propia sin cambios."
                )
        validate(self.root, name, old)
        with self.db:
            number = self.db.execute(
                "INSERT INTO changes(project,chat,name,old,new,state,target) VALUES(?,?,?,?,?,'writing',?)",
                (self.key, self.id, name, old, new, target),
            ).lastrowid
        try:
            write(self.root, name, old, new)
        except BaseException:
            self.recover()
            raise
        self.finish(number, "applied", target)
