"""Which files PatchDawn made or took away, while a write is not finished.

Trying to write is not the same as having written. After a closed program, only what
is written down here counts as ours. A file with the same text that somebody else
saved is never replaced or deleted.
"""

from continuum_code.workspace import placing

GROUP = "group"


def ensure_tables(db):
    # `mark` names our finished file and `taken` says that a file left its place.
    db.execute("""CREATE TABLE IF NOT EXISTS write_traces(
        project TEXT NOT NULL, job TEXT NOT NULL, name TEXT NOT NULL,
        hidden TEXT NOT NULL, mark TEXT NOT NULL DEFAULT '',
        taken INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(project,hidden))""")


class Trace(placing.Trace):
    def __init__(self, store, job, name):
        """Write the private name down. Called inside a transaction."""
        super().__init__()
        self.store = store
        store.db.execute(
            "INSERT INTO write_traces(project,job,name,hidden) VALUES(?,?,?,?)",
            (store.key, str(job), name, self.hidden),
        )

    def _note(self, column, value):
        with self.store.db as db:
            db.execute(
                f"UPDATE write_traces SET {column}=? WHERE project=? AND hidden=?",
                (value, self.store.key, self.hidden),
            )

    def made(self, mark):
        self._note("mark", mark)

    def taken(self):
        self._note("taken", 1)


def _rows(store, job, name):
    return store.db.execute(
        "SELECT * FROM write_traces WHERE project=? AND job=? AND name=? ORDER BY rowid",
        (store.key, str(job), name),
    ).fetchall()


def settle(store, job, name, *texts):
    """Put away what an interrupted write of this file left under private names."""
    rows = _rows(store, job, name)
    marks = [row["mark"] for row in rows]
    known = [text for text in texts if text is not None]
    for row in reversed(rows):
        placing.settle_in(store.root, name, row["hidden"], row["mark"], marks, known)


def ours(store, job, name, new):
    """Tell whether this job made what is there now. `new` None is a file taken away.

    The answer is None when nothing was written down, as in version 12.4.
    """
    rows = _rows(store, job, name)
    if not rows:
        return None
    if new is None:
        return any(row["taken"] for row in rows)
    now = placing.current(store.root, name)
    return bool(now) and any(row["mark"] == now for row in rows)


def forget(store, job):
    """Inside a transaction, once nothing of this job is unfinished."""
    store.db.execute(
        "DELETE FROM write_traces WHERE project=? AND job=?", (store.key, str(job))
    )
