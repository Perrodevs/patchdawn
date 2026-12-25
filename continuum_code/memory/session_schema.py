"""SQLite schema boundaries and offline, non-destructive downgrade for PatchDawn."""

import fcntl
import os
import sqlite3
import stat
import sys
import tempfile
from contextlib import closing
from pathlib import Path

VERSION = 3
INDEXES = {
    "usage_by_chat": "usage_log(chat)",
    "changes_by_chat": "changes(project,chat,state,id)",
    "tasks_by_state": "tasks(project,state,id)",
}


def location():
    """Say where the data folder is or would be, without creating it."""
    chosen = os.environ.get("CONTINUUM_HOME")
    if chosen is None:
        return Path.home() / ".local/share/continuum-code"
    return Path(chosen).expanduser()


def home():
    p = location()
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (
        not p.is_dir()
        or p.is_symlink()
        or p.stat().st_uid != os.getuid()
        or p.stat().st_mode & 0o077
    ):
        raise ValueError("Session directory must be private (700).")
    return p


class Connection(sqlite3.Connection):
    """Keep maintenance exclusive with respect to running 3.x clients."""

    lock = None

    def close(self):
        try:
            super().close()
        finally:
            if self.lock is not None:
                self.lock.close()
                self.lock = None


def connect(folder, *, maintenance=False):
    path = folder / "sessions.sqlite3"
    fd = os.open(folder / "schema.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    lock = os.fdopen(fd, "r+b")
    try:
        try:
            fcntl.flock(
                lock, (fcntl.LOCK_EX if maintenance else fcntl.LOCK_SH) | fcntl.LOCK_NB
            )
        except BlockingIOError as exc:
            raise ValueError(
                "Session store busy. Close other PatchDawn processes."
            ) from exc
        if not maintenance and not os.path.lexists(path):
            try:
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except FileExistsError:
                pass
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
        ):
            raise ValueError("Unsafe session database. Existing file preserved.")
        db = sqlite3.connect(
            path.absolute().as_uri() + "?mode=rw",
            uri=True,
            timeout=3,
            factory=Connection,
        )
        db.lock = lock
        return db
    except BaseException:
        lock.close()
        raise


def version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def integrity(db):
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("Session integrity check failed. Existing file preserved.")


def backup(db, folder):
    """Caller holds BEGIN IMMEDIATE. A separate reader copies the committed snapshot."""
    previous = version(db)
    integrity(db)
    fd, tmp = tempfile.mkstemp(
        dir=folder, prefix=f"sessions-v{previous}-", suffix=".tmp"
    )
    os.close(fd)
    target = Path(tmp).with_suffix(".sqlite3")
    try:
        path = folder / "sessions.sqlite3"
        with (
            closing(
                sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
            ) as source,
            closing(sqlite3.connect(tmp)) as copy,
        ):
            source.backup(copy)
            integrity(copy)
            if version(copy) != previous:
                raise ValueError("Backup version mismatch.")
        with open(tmp, "rb") as data:
            os.fsync(data.fileno())
        os.link(tmp, target)
        return target
    finally:
        Path(tmp).unlink(missing_ok=True)


def check_layout(db, old):
    # The version alone cannot identify a database accidentally copied here.
    if old:
        db.execute("SELECT id,project,updated,history,pending FROM chats LIMIT 0")
    if old >= 2:
        db.execute("SELECT revision FROM chats LIMIT 0")
        db.execute(
            "SELECT id,project,chat,name,old,new,state,target FROM changes LIMIT 0"
        )
    if old == VERSION:
        for name, columns in INDEXES.items():
            row = db.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND name=?", (name,)
            ).fetchone()
            if row is None or row[0] != f"CREATE INDEX {name} ON {columns}":
                raise ValueError("Unexpected session indexes. Existing file preserved.")


def upgrade(db, folder, ensure_tables):
    saved = None
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = version(db)
        if old > VERSION or old < 0:
            raise ValueError("This database requires a newer version.")
        check_layout(db, old)
        if old == 0:
            if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise ValueError(
                    "Unrecognized session database. Existing file preserved."
                )
            db.execute(
                "CREATE TABLE chats(id INTEGER PRIMARY KEY, project TEXT, updated REAL, history TEXT, pending TEXT)"
            )
            db.execute("CREATE INDEX project_chats ON chats(project,updated)")
        elif old < VERSION:
            saved = backup(db, folder)
        if old < 2:
            db.execute(
                "ALTER TABLE chats ADD COLUMN revision INTEGER NOT NULL DEFAULT 0"
            )
            db.execute("""CREATE TABLE changes(id INTEGER PRIMARY KEY, project TEXT, chat INTEGER, name TEXT,
                  old TEXT, new TEXT, state TEXT, target INTEGER)""")
            db.execute("CREATE INDEX project_changes ON changes(project,state)")
        ensure_tables()
        if old < VERSION:
            db.execute(
                "SELECT id,project,updated,history,pending,revision FROM chats LIMIT 0"
            )
            for name, columns in INDEXES.items():
                db.execute(f"CREATE INDEX {name} ON {columns}")
            db.execute(f"PRAGMA user_version={VERSION}")
            integrity(db)
    return saved


def downgrade(folder, confirm):
    with closing(connect(folder, maintenance=True)) as db:
        if version(db) != VERSION:
            raise ValueError("Only version 3 session databases can be downgraded.")
        if not confirm():
            return None
        with db:
            db.execute("BEGIN IMMEDIATE")
            if version(db) != VERSION:
                raise ValueError("Session database changed.")
            check_layout(db, VERSION)
            saved = backup(db, folder)
            for name in INDEXES:
                db.execute(f"DROP INDEX {name}")
            db.execute("PRAGMA user_version=2")
            integrity(db)
        return saved


def main():
    from continuum_code.terminal.language import t  # It imports this module.

    if len(sys.argv) != 1 or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Run session_schema.py in an interactive terminal.")
    folder = home()
    print(t("Close all PatchDawn sessions before switching back to 2.2.3."))
    print(t("Store"), ascii(str(folder)))
    print(
        t("This saves a backup, keeps all rows and removes only the three new indexes.")
    )
    saved = downgrade(
        folder, lambda: input("Type DOWNGRADE to switch to schema 2 › ") == "DOWNGRADE"
    )
    print(
        t("Cancelled.")
        if not saved
        else t("Schema 2 ready. Private backup · {name}", name=saved.name)
    )


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt, OSError, sqlite3.Error, ValueError) as exc:
        sys.exit("Stopped. " + str(exc))
