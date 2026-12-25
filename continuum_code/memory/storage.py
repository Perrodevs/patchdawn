"""Local SQLite session store. The database never lives inside the working copy."""

import fcntl
import json
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass

from continuum_code.agents import away, goal_templates, goals
from continuum_code.core import proof
from continuum_code.execution import project_tests
from continuum_code.integrations import open_skills
from continuum_code.integrations.mcp import mcp_servers
from continuum_code.knowledge import library, research, study
from continuum_code.memory import (
    chat_library,
    context_panel,
    origins,
    personal_memory,
    project_memory,
    rewind,
    session_schema,
    timeline,
    traces,
)
from continuum_code.memory.session_schema import home
from continuum_code.models import eval_cases, evaluation, performance
from continuum_code.terminal.language import said, t
from continuum_code.workspace import hooks, learn, project_rules
from continuum_code.workspace.workspace import (
    clean,
    has_secret,
    new_test,
    read,
    redact,
    validate,
    write,
)


def title_key(text):
    return unicodedata.normalize("NFC", " ".join(text.split()).casefold())


def search_key(text):
    """Ignore accents when browsing, keeping title uniqueness and resume exact."""
    return "".join(
        c
        for c in unicodedata.normalize("NFD", title_key(text))
        if not unicodedata.combining(c)
    )


SHORTCUTS = {
    "pendientes": "pending",
    "favoritos": "favorites",
    "archivados": "archived",
    "proyectos": "projects",
    "hoy": "today",
    "semana": "week",
    "mes": "month",
}


def _requests(history, query):
    # Redaction replaces spans with [REDACTED]. Only an ordinary query
    # missing from the original can safely skip the expensive redaction.
    prefilter = (
        query and query not in "redacted" and "[" not in query and "]" not in query
    )
    for m in json.loads(history):
        if m["role"] != "user" or m.get("checkpoint"):
            continue
        kind = m.get("kind")
        if kind not in (None, "request", "goal_request"):
            continue
        text = m["content"]
        if not kind and text.startswith(
            ("Excerpt from ", "Snippets read", "Fragmento de ", "Fragmentos leídos")
        ):
            continue
        if text in ("Retry after failure", "Reintento tras fallo"):
            continue
        if prefilter and query not in search_key(
            text if text.isprintable() else clean(text)
        ):
            continue
        visible = " ".join(clean(redact(text)).split())
        if not query or query in search_key(visible):
            yield visible


def session_title(text):
    if not text.isprintable() or len(text) > 80 or has_secret(text):
        raise ValueError(
            "Choose a visible name without credentials, up to 80 characters."
        )
    title = " ".join(text.split())
    if not title or title.isdecimal():
        raise ValueError("Try /rename Study notes. Numbers are reserved for /resume.")
    return title


@dataclass(frozen=True)
class ChatSummary:
    number: int
    when: str
    label: str
    pending: int
    current: bool
    favorite: bool = False
    archived: bool = False
    parent: int = 0

    def shortcut(self):
        marks = t("favorite") if self.favorite else ""
        suffix = "".join(" · " + text for text in (marks, self.status) if text)
        return f"/resume {self.number} · {self.when} · {self.label}{suffix}"

    @property
    def status(self):
        parts = [t("{count} pending", count=self.pending)] if self.pending else []
        if self.parent:
            parts.append(t("branch of #{parent}", parent=self.parent))
        return " · ".join(parts)


class Store:
    @staticmethod
    def identity(root, profile=""):
        # Preserve the legacy key for Balanced and verify the same directory
        # identity for every profile, including connected workspace members.
        info = root.stat()
        parts = [str(root), info.st_dev, info.st_ino]
        if profile:
            parts.append(profile)
        return json.dumps(parts)

    def __init__(self, root, *, profile=""):
        self.root = root
        self.profile = profile
        self.key = self.identity(root, profile)
        folder = home()
        self.db = session_schema.connect(folder)
        self.db.row_factory = sqlite3.Row
        # Something you erase should not stay readable inside the file.
        self.db.execute("PRAGMA secure_delete=ON").fetchall()
        self.batch = self.attempt = self.id = None
        self.approval = ""
        self.rev = 0
        try:
            with self.exclusive():
                self.backup_path = session_schema.upgrade(
                    self.db, folder, self._ensure_tables
                )
                self.recover()
        except BaseException:
            self.db.close()
            raise

    def _ensure_tables(self):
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
        # Separate from model history. Older clients can still read the chats.
        self.db.execute("""CREATE TABLE IF NOT EXISTS chat_titles(
                chat INTEGER PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL,
                lookup TEXT NOT NULL, UNIQUE(project,lookup))""")
        # Derived index only. Never migrate or rewrite the original chat JSON.
        self.db.execute("""CREATE TABLE IF NOT EXISTS project_decisions(
                id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
                name TEXT NOT NULL, value_key TEXT NOT NULL, topic TEXT NOT NULL,
                choice TEXT NOT NULL, chat INTEGER, entry INTEGER,
                UNIQUE(project,name,value_key))""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS decision_scans(
                project TEXT NOT NULL, chat INTEGER NOT NULL, revision INTEGER NOT NULL,
                entries INTEGER NOT NULL, PRIMARY KEY(project,chat))""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS decision_aliases(
                project TEXT NOT NULL, alias TEXT NOT NULL, name TEXT NOT NULL,
                PRIMARY KEY(project,alias))""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS decision_opt_out(
                project TEXT PRIMARY KEY)""")
        project_memory.ensure_tables(self.db)
        self.db.execute("""CREATE TABLE IF NOT EXISTS tasks(
                id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat INTEGER,
                revision INTEGER NOT NULL, prompt TEXT NOT NULL, readonly INTEGER NOT NULL,
                state TEXT NOT NULL, step TEXT NOT NULL)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS project_tasks ON tasks(project,id)")
        goals.ensure_tables(self.db)
        goal_templates.ensure_tables(self.db)
        away.ensure_tables(self.db)
        evaluation.ensure_tables(self.db)
        eval_cases.ensure_tables(self.db)
        library.ensure_tables(self.db)
        research.ensure_tables(self.db)
        study.ensure_tables(self.db)
        performance.ensure_tables(self.db)
        rewind.ensure_tables(self.db)
        traces.ensure_tables(self.db)
        timeline.ensure_tables(self.db)
        proof.ensure_tables(self.db)
        chat_library.ensure_tables(self.db)
        personal_memory.ensure_tables(self.db)
        context_panel.ensure_tables(self.db)
        origins.ensure_tables(self.db)
        project_rules.ensure_tables(self.db)
        project_tests.ensure_tables(self.db)
        project_tests.container.ensure_tables(self.db)
        open_skills.ensure_tables(self.db)
        mcp_servers.ensure_tables(self.db)
        hooks.ensure_tables(self.db)
        learn.ensure_tables(self.db)

    @contextmanager
    def exclusive(self):
        # Coordinate short filesystem operations, never block while waiting for a model.
        with (home() / "writes.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.identity(self.root, self.profile) != self.key:
                raise ValueError("Folder replaced. Choose the project again.")
            yield

    def check_revision(self):
        if self.id is None:
            return
        row = self.db.execute(
            "SELECT revision FROM chats WHERE id=? AND project=?", (self.id, self.key)
        ).fetchone()
        if not row or row["revision"] != self.rev:
            raise ValueError("Another terminal updated this session. Revision locked.")

    def unfinished(self):
        return (
            self.db.execute(
                "SELECT 1 FROM tasks WHERE project=? AND state IN ('running','pending','paused') LIMIT 1",
                (self.key,),
            ).fetchone()
            is not None
        )

    def latest_id(self):
        # The picker and /resume need one identifier, not twenty full chats.
        row = self.db.execute(
            """SELECT id FROM chats WHERE project=? AND id NOT IN (
                   SELECT chat FROM chat_marks WHERE archived=1)
               ORDER BY updated DESC, id DESC LIMIT 1""",
            (self.key,),
        ).fetchone()
        return row["id"] if row else None

    def sessions(self):
        return self.db.execute(
            "SELECT id,updated,history,pending FROM chats WHERE project=? ORDER BY updated DESC, id DESC LIMIT 20",
            (self.key,),
        ).fetchall()

    def title(self):
        row = self.db.execute(
            "SELECT title FROM chat_titles WHERE project=? AND chat=?",
            (self.key, self.id),
        ).fetchone()
        return row["title"] if row else ""

    def resolve_chat(self, arg):
        if not arg:
            return self.latest_id()
        if arg.isdecimal():
            if len(arg) > 19 or not 0 < int(arg) < 2**63:
                raise ValueError("Session number out of range.")
            return int(arg)
        row = self.db.execute(
            "SELECT chat FROM chat_titles WHERE project=? AND lookup=?",
            (self.key, title_key(arg)),
        ).fetchone()
        if not row:
            if arg.startswith("#") and arg[1:].isdecimal():
                return self.resolve_chat(arg[1:])
            raise ValueError(
                "Chat not found. Use /chats to search by title or words you wrote."
            )
        return row["chat"]

    def session_lines(self, arg):
        """Select by project, showing visible requests only, never raw proposals."""
        query = model = show = period = ""
        page = 1
        arg = SHORTCUTS.get(arg, arg)
        if arg == "projects":
            return self.project_lines()
        if arg in chat_library.VIEWS[1:]:
            show = arg
        elif arg in chat_library.PERIODS[1:]:
            period = arg
        elif arg.startswith(("model ", "modelo ")) and arg.split(None, 1)[1:]:
            model = arg.split(None, 1)[1].strip()
        elif arg.startswith(("search ", "buscar ")) and arg[7:].strip():
            query = title_key(arg[7:])
        elif arg.isdecimal() and len(arg) <= 8 and int(arg) > 0:
            page = int(arg)
        elif arg:
            raise ValueError(
                "Try /sessions 2, favorites, archived, pending, today, week, month, "
                "model NAME, projects or search pizza."
            )
        paged = not (query or show or period or model)
        rows = self.chat_rows(
            query,
            offset=20 * (page - 1),
            limit=21 if paged else None,
            show=show,
            since=chat_library.since(period),
            model=model,
        )
        lines = []
        for row in rows:
            if paged and len(lines) == 20:
                lines.append(
                    t("  More conversations · /sessions {value}", value=page + 1)
                )
                break
            marker = "›" if row.current else " "
            lines.append(f"{marker} {row.shortcut()}")
        if lines:
            return lines
        if show == "favorites":
            return [t("  No favorites yet. Open a chat and type /favorite to keep it.")]
        if show == "archived":
            return [
                t("  No archived chats. Type /archive in a chat you no longer need.")
            ]
        if model:
            return [
                t("  No chats with that model. Chats remember it from version 10.2 on.")
            ]
        if arg:
            return [t("  No matching sessions. Use /chats to browse without a filter.")]
        return [
            t(
                "  No matching sessions here. Send a message to start a chat or switch with /profile."
            )
        ]

    def project_lines(self):
        """List folders with chats in this profile, without opening any of them."""
        lines = []
        for root, count, last, here in chat_library.projects(self):
            when = time.strftime("%d/%m %H:%M", time.localtime(last))
            chats = "1 chat" if count == 1 else f"{count} chats"
            marker = "›" if here else " "
            lines.append(f"{marker} {clean(root.name)} · {chats} · {when}")
            lines.append(f"      {clean(str(root))}")
        lines.append(
            t("  Type /project and choose one of these folders to see its chats.")
        )
        return lines

    def chat_rows(
        self,
        query="",
        pending=False,
        offset=0,
        limit=None,
        *,
        show="",
        since=0,
        model="",
    ):
        """Return only visible metadata. Close the cursor before waiting for keys."""
        query = search_key(query)
        model = model.casefold()
        sql = """SELECT c.id,c.updated,c.history,c.pending,t.title,
               coalesce(m.favorite,0) AS favorite,coalesce(m.archived,0) AS archived,
               coalesce(m.parent,0) AS parent
               FROM chats c LEFT JOIN chat_titles t ON c.id=t.chat AND c.project=t.project
               LEFT JOIN chat_marks m ON c.id=m.chat AND c.project=m.project
               WHERE c.project=?"""
        # Archived chats only appear in their own list. Pending work is never hidden.
        if pending or show == "pending":
            sql += " AND c.pending!='{}'"
        elif show == "archived":
            sql += " AND m.archived=1"
        else:
            sql += " AND coalesce(m.archived,0)=0"
        if show == "favorites":
            sql += " AND m.favorite=1"
        args = (self.key,)
        if since:
            sql += " AND c.updated>=?"
            args += (since,)
        sql += " ORDER BY c.updated DESC,c.id DESC"
        if not query and not model and limit is not None:
            sql += " LIMIT ? OFFSET ?"
            args += (limit, offset)
            offset = 0
        results = []
        for row in self.db.execute(sql, args):
            title = row["title"] or ""
            if model and not any(
                model in name.casefold()
                for name in chat_library.used(json.loads(row["history"]))
            ):
                continue
            if query and query not in search_key(title):
                match = next(_requests(row["history"], query), None)
                if match is None:
                    continue
                label = (title + " · " if title else "") + match
            else:
                label = title or next(_requests(row["history"], ""), t("Untitled"))
            when = time.strftime("%d/%m %H:%M", time.localtime(row["updated"]))
            count = len(json.loads(row["pending"]))
            if offset:
                offset -= 1
                continue
            results.append(
                ChatSummary(
                    row["id"],
                    when,
                    label[:80],
                    count,
                    row["id"] == self.id,
                    bool(row["favorite"]),
                    bool(row["archived"]),
                    row["parent"],
                )
            )
            if limit is not None and len(results) == limit:
                break
        return results

    def load(self, number):
        row = self.db.execute(
            "SELECT * FROM chats WHERE project=? AND id=?", (self.key, number)
        ).fetchone()
        if row is None:
            raise ValueError(
                "Session not found here. Use /chats to choose a saved chat."
            )
        self.id = row["id"]
        self.rev = row["revision"]
        return json.loads(row["history"]), json.loads(row["pending"])

    def save(
        self,
        history,
        pending,
        *,
        title=None,
        task=None,
        step=None,
        memory_only=False,
        fleet_ids=(),
    ):
        if not history and not pending and self.id is None:
            return
        number, rev = self.id, self.rev
        new_task = task is None and pending and step == "proposal"
        with self.db:
            saved = history
            if new_task:
                # Combined parallel and plugin proposals have no in-flight task.
                # Publish their checkpoint and chat together, or neither.
                task = self.db.execute(
                    """INSERT INTO tasks(project,prompt,readonly,revision,state,step)
                       VALUES(?,?,0,0,'pending','proposal')""",
                    (self.key, redact(history[-1]["content"].splitlines()[0])[:140]),
                ).lastrowid
                saved = [*history[:-1], dict(history[-1], task_id=task)]
            args = (
                time.time(),
                json.dumps(saved, ensure_ascii=False),
                json.dumps(pending, ensure_ascii=False),
            )
            if number is None:
                number = self.db.execute(
                    "INSERT INTO chats(updated,history,pending,project) VALUES(?,?,?,?)",
                    (*args, self.key),
                ).lastrowid
                rev = 0
            else:
                if not self.db.execute(
                    """UPDATE chats SET updated=?, history=?, pending=?, revision=revision+1
                       WHERE id=? AND revision=? AND NOT EXISTS (
                           SELECT 1 FROM applying WHERE chat=chats.id)""",
                    (*args, self.id, self.rev),
                ).rowcount:
                    raise ValueError(
                        "Another terminal updated this session. Use /new or /resume."
                    )
                rev += 1
                if memory_only:
                    # A view-only change leaves the original turns and proposal intact.
                    # Never revive work already stale before this transition.
                    self.db.execute(
                        """UPDATE tasks SET revision=? WHERE project=? AND chat=?
                           AND revision=? AND state IN ('paused','running','pending')""",
                        (rev, self.key, number, self.rev),
                    )
            if task is not None:
                self.db.execute(
                    """UPDATE tasks SET chat=?,revision=?,step=coalesce(?,step),
                       state=CASE WHEN ?='reply' THEN 'completed'
                                  WHEN ?='discarded' THEN 'cancelled' ELSE state END
                       WHERE id=? AND project=? AND (chat IS NULL OR chat=?)
                       AND state IN ('running','paused','pending')""",
                    (number, rev, step, step, step, task, self.key, number),
                )
            if title is not None:
                title = session_title(title)
                try:
                    self.db.execute(
                        """INSERT INTO chat_titles(chat,project,title,lookup) VALUES (?,?,?,?)
                           ON CONFLICT(chat) DO UPDATE SET title=excluded.title,lookup=excluded.lookup""",
                        (number, self.key, title, title_key(title)),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError(
                        "A session with that name already exists in this project."
                    ) from exc
            if fleet_ids:
                from continuum_code.agents import fleet_queue

                fleet_queue.staged(self, fleet_ids, in_transaction=True)
        if new_task:
            history[-1]["task_id"] = task
        self.id, self.rev = number, rev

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
                "content": "Applied to original · " + name,
                "change_id": number,
            }
        )
        batch = self.db.execute(
            "SELECT batch FROM batches WHERE change_id=?", (number,)
        ).fetchone()
        if batch:
            history[-1]["batch_id"] = batch[0]
            if batch[0].startswith("task:"):
                self.db.execute(
                    """UPDATE tasks SET step=?,state=CASE WHEN ? THEN state ELSE 'completed' END
                       WHERE id=? AND project=? AND chat=?""",
                    (
                        "partial" if pending else "applied",
                        bool(pending),
                        batch[0][5:],
                        self.key,
                        row["id"],
                    ),
                )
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

    def mark_undone(self, target):
        self.db.execute(
            "UPDATE changes SET state='undone' WHERE project=? AND id=?",
            (self.key, target),
        )
        task = self.db.execute(
            """UPDATE tasks SET state='reverted' WHERE project=? AND step='applied' AND state='completed'
               AND 'task:'||id=(SELECT batch FROM batches WHERE change_id=?)
               AND NOT EXISTS (SELECT 1 FROM batches b JOIN changes c ON c.id=b.change_id
                               WHERE b.batch='task:'||tasks.id AND c.state='applied') RETURNING id""",
            (self.key, target),
        )
        task = task.fetchone()
        self.forget_evidence(target)
        return task[0] if task else None

    def forget_evidence(self, target):
        """A check of a plan step stops counting when its change is taken back."""
        self.db.execute(
            """UPDATE goal_context SET evidence=NULL WHERE (goal,position) IN
            (SELECT goal,position FROM goal_steps WHERE 'task:'||task=
                (SELECT batch FROM batches WHERE change_id=?))""",
            (target,),
        )

    def together(self, edits, finish, check=lambda: None):
        """Write several files as one step, or none. See rewind.write_group.

        `check` runs with the lock, to stop when the journal changed after the yes.
        """
        with self.exclusive():
            self.recover()
            self.check_revision()
            check()
            for edit in edits:
                # What the person approved is what is still there.
                validate(self.root, edit["name"], edit["old"], **rewind._made(edit))
            return rewind.write_group(self, edits, finish)

    def record_undo(self, steps):
        """Mark changes as undone, after their files went back. In a transaction."""
        for target, name, old, new in steps:
            number = self.db.execute(
                """INSERT INTO changes(project,chat,name,old,new,state,target)
                   VALUES(?,?,?,?,?,'reverted',?)""",
                (self.key, self.id, name, old, new, target),
            ).lastrowid
            origins.note(self, number, target)
            self.mark_undone(target)

    def record_group(self, edits, batch):
        """Add writes that already reached the disk. Called inside a transaction."""
        numbers = []
        for edit in edits:
            number = self.db.execute(
                """INSERT INTO changes(project,chat,name,old,new,state,target)
                   VALUES(?,?,?,?,?,'applied',NULL)""",
                (self.key, self.id, edit["name"], edit["old"], edit["new"]),
            ).lastrowid
            origins.note(self, number, None)
            self.db.execute("INSERT INTO batches VALUES(?,?)", (number, batch))
            numbers.append(number)
        return numbers

    def finish(self, number, state, target):
        with self.db:
            if state == "applied" and target is not None:
                self.mark_undone(target)
                state = "reverted"
            self.db.execute("UPDATE changes SET state=? WHERE id=?", (state, number))
            if state == "applied":
                self._acknowledge(number)
            self.db.execute("DELETE FROM applying WHERE change_id=?", (number,))
            traces.forget(self, number)

    def recover(self):
        self.recovered_rewind = rewind.recover(self)
        for row in self.db.execute(
            "SELECT * FROM changes WHERE project=? AND state='writing'", (self.key,)
        ).fetchall():
            try:
                traces.settle(self, row["id"], row["name"], row["old"], row["new"])
            except OSError as exc:
                # The next start tries again. Until then the journal keeps it.
                print(
                    t("  ▲ Not back yet ·"), clean(row["name"]), "·", clean(said(exc))
                )
                continue
            try:
                text = read(self.root, row["name"])
            except FileNotFoundError:
                text = None
            except (OSError, ValueError, RuntimeError):
                text = object()
            state = (
                "applied"
                if text == row["new"]
                and traces.ours(self, row["id"], row["name"], row["new"]) is not False
                else "cancelled"
                if text == row["old"]
                else "conflict"
            )
            self.finish(row["id"], state, row["target"])
            print(
                t("  Recovered without repeating writes ·"), clean(row["name"]), state
            )

    def commit(self, name, old, new, target=None, *, remove=False):
        """Write one file through the journal and return the number of the change.

        `remove` is only for a deletion that the person asked for and confirmed.
        """
        self.attempt = None
        with self.exclusive():
            self.recover()
            try:
                return self._commit(name, old, new, target, remove=remove)
            except BaseException:
                self.recover()
                raise

    def _commit(self, name, old, new, target, *, remove=False):
        # Tests can be added, or removed again when the journal shows who made them.
        test = new_test(name)
        made = {"created": True} if test and old is None else {}
        if target is not None:
            latest = self.db.execute(
                "SELECT id FROM changes WHERE project=? AND name=? AND state='applied' ORDER BY id DESC LIMIT 1",
                (self.key, name),
            ).fetchone()
            if not latest or latest["id"] != target:
                raise ValueError("Backup changed. Check /backups before undoing.")
        if new is None and not remove:
            original = self.db.execute(
                "SELECT name,new FROM changes WHERE id=? AND project=? AND old IS NULL AND state='applied'",
                (target, self.key),
            ).fetchone()
            if not original or tuple(original) != (name, old):
                raise ValueError(
                    "Only unchanged files created by PatchDawn can be removed."
                )
            made = {"created": True} if test else {}
        validate(self.root, name, old, **made)
        with self.db:
            number = self.db.execute(
                "INSERT INTO changes(project,chat,name,old,new,state,target) VALUES(?,?,?,?,?,'writing',?)",
                (self.key, self.id, name, old, new, target),
            ).lastrowid
            origins.note(self, number, target)
            trace = traces.Trace(self, number, name)
            if self.batch and target is None:
                if self.batch.startswith("task:") and self.batch[5:].isdigit():
                    goals.guard(self, int(self.batch[5:]), (name,))
                self.db.execute("INSERT INTO batches VALUES(?,?)", (number, self.batch))
            # The insert above takes SQLite's writer lock before the revision check.
            self.check_revision()
            if target is None and self.id is not None:
                self.db.execute(
                    "INSERT INTO applying VALUES(?,?,?)", (self.id, self.rev, number)
                )
                self.attempt = number
        write(self.root, name, old, new, **made, trace=trace)
        self.finish(number, "applied", target)
        return number
