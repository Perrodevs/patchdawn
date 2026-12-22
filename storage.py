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
        # Track the exact chat revision during a write. Older sessions need no migration.
        self.db.execute("""CREATE TABLE IF NOT EXISTS applying(
                chat INTEGER PRIMARY KEY, revision INTEGER NOT NULL,
                change_id INTEGER NOT NULL UNIQUE)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS batches(
                change_id INTEGER PRIMARY KEY, batch TEXT NOT NULL)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS usage_log(
                chat INTEGER, received INTEGER, generated INTEGER, cached INTEGER,
                partial INTEGER)""")
        self.batch = None
        self.attempt = None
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

    def latest_id(self):
        # The picker and /resume need one identifier, not twenty full chats.
        row = self.db.execute(
            "SELECT id FROM chats WHERE project=? ORDER BY updated DESC, id DESC LIMIT 1",
            (self.key,),
        ).fetchone()
        return row["id"] if row else None

    def sessions(self):
        return self.db.execute(
            "SELECT id,updated,history,pending FROM chats WHERE project=? ORDER BY updated DESC, id DESC LIMIT 20",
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
                    """UPDATE chats SET updated=?, history=?, pending=?, revision=revision+1
                       WHERE id=? AND revision=? AND NOT EXISTS (
                           SELECT 1 FROM applying WHERE chat=chats.id)""",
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

    def last_batch(self):
        return self.db.execute(
            """
            SELECT c.* FROM changes c JOIN batches b ON c.id=b.change_id
            WHERE c.project=? AND c.chat=? AND c.state='applied' AND b.batch=(
                SELECT b.batch FROM changes c JOIN batches b ON c.id=b.change_id
                WHERE c.project=? AND c.chat=? ORDER BY c.id DESC LIMIT 1)
            ORDER BY c.id DESC""",
            (self.key, self.id, self.key, self.id),
        ).fetchall()

    def _acknowledge(self, number):
        # Called inside finish's transaction, including after an unexpected exit.
        row = self.db.execute(
            """
            SELECT c.id, c.history, c.pending, w.name, w.old, w.new
            FROM applying a JOIN chats c ON c.id=a.chat AND c.revision=a.revision
            JOIN changes w ON w.id=a.change_id AND w.chat=c.id AND w.project=c.project
            WHERE w.id=? AND c.project=?""",
            (number, self.key),
        ).fetchone()
        if not row:
            return
        pending = json.loads(row["pending"])
        name = row["name"]
        if pending.get(name) != [row["old"], row["new"]]:
            return
        del pending[name]
        history = json.loads(row["history"])
        history.append(
            {
                "role": "assistant",
                "content": "Aplicado en el original · " + name,
                "change_id": number,
            }
        )
        batch = self.db.execute(
            "SELECT batch FROM batches WHERE change_id=?", (number,)
        ).fetchone()
        if batch:
            history[-1]["batch_id"] = batch[0]
        self.db.execute(
            """
            UPDATE chats SET history=?,pending=?,revision=revision+1,updated=?
            WHERE id=?""",
            (
                json.dumps(history, ensure_ascii=False),
                json.dumps(pending, ensure_ascii=False),
                time.time(),
                row["id"],
            ),
        )

    def applied_event(self):
        """Adopt only the acknowledgement for this attempt, even after Ctrl+C."""
        if self.attempt is None:
            return None
        row = self.db.execute(
            "SELECT history FROM chats WHERE id=? AND project=? AND revision=?",
            (self.id, self.key, self.rev + 1),
        ).fetchone()
        if row:
            history = json.loads(row["history"])
            if history and history[-1].get("change_id") == self.attempt:
                self.rev += 1
                return history[-1]
        return None

    def finish(self, number, state, target):
        with self.db:
            if state == "applied" and target is not None:
                self.db.execute(
                    "UPDATE changes SET state='undone' WHERE project=? AND id=?",
                    (self.key, target),
                )
                state = "reverted"
            self.db.execute("UPDATE changes SET state=? WHERE id=?", (state, number))
            if state == "applied":
                self._acknowledge(number)
            self.db.execute("DELETE FROM applying WHERE change_id=?", (number,))

    def recover(self):
        for row in self.db.execute(
            "SELECT * FROM changes WHERE project=? AND state='writing'", (self.key,)
        ).fetchall():
            try:
                text = read(self.root, row["name"])
            except FileNotFoundError:
                text = None
            except (OSError, ValueError, RuntimeError):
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
        self.attempt = None
        with self.exclusive():
            self.recover()
            try:
                self._commit(name, old, new, target)
            except BaseException:
                self.recover()
                raise

    def _commit(self, name, old, new, target):
        if target is not None:
            latest = self.db.execute(
                "SELECT id FROM changes WHERE project=? AND name=? AND state='applied' ORDER BY id DESC LIMIT 1",
                (self.key, name),
            ).fetchone()
            if not latest or latest["id"] != target:
                raise ValueError(
                    "El respaldo cambió. Revisa /backups antes de deshacer."
                )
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
            if self.batch and target is None:
                self.db.execute("INSERT INTO batches VALUES(?,?)", (number, self.batch))
            # The insert above takes SQLite's writer lock before the revision check.
            self.check_revision()
            if target is None and self.id is not None:
                self.db.execute(
                    "INSERT INTO applying VALUES(?,?,?)", (self.id, self.rev, number)
                )
                self.attempt = number
        write(self.root, name, old, new)
        self.finish(number, "applied", target)
