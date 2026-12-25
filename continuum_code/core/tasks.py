"""Project-local checkpoints. Only the foreground task holds a live lease."""

import fcntl
from contextlib import contextmanager

from continuum_code.agents import goals
from continuum_code.memory.storage import home
from continuum_code.terminal.language import t
from continuum_code.workspace.workspace import clean, redact


def proposal_id(history):
    for event in reversed(history):
        if "implementation" in event:
            return event.get("task_id")
    return None


def find(store, number):
    row = store.db.execute(
        "SELECT * FROM tasks WHERE project=? AND id=?", (store.key, number)
    ).fetchone()
    if not row:
        raise ValueError("Task not found in this project.")
    return row


@contextmanager
def lease(number):
    # The OS drops the lock even on SIGKILL. Never guess from a timestamp.
    with (home() / f"task-{number}.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def status(row):
    with lease(row["id"]) as acquired:
        if not acquired:
            return "running"
        if row["state"] == "running":
            return "interrupted"
        return row["state"]


def update(store, number, state):
    with store.db:
        store.db.execute(
            """UPDATE tasks SET state=? WHERE project=? AND id=?
               AND state IN ('running','pending','paused')""",
            (state, store.key, number),
        )


@contextmanager
def execute(
    session,
    prompt,
    readonly,
    number=None,
    *,
    step="generate",
    goal_step=None,
    paid=False,
):
    store = session.store
    db = store.db
    creating = number is None
    try:
        if creating:
            number = db.execute(
                """INSERT INTO tasks(project,chat,revision,prompt,readonly,state,step)
                   VALUES(?,?,?,?,?,'running',?)""",
                (store.key, store.id, store.rev, redact(prompt), readonly, step),
            ).lastrowid
            store.check_revision()
            if goal_step:
                goals.bind(store, number, goal_step, paid)
        with lease(number) as acquired:
            if not acquired:
                raise ValueError("Task is running in another terminal.")
            if creating:
                db.commit()
            else:
                row = find(store, number)
                if row["state"] not in ("running", "pending", "paused"):
                    link = goals.linked(store, number)
                    raise ValueError(
                        "This task has already ended."
                        + (f" Review /goal show {link['goal']}." if link else "")
                    )
                update(store, number, "running")
            session.task_id = session.last_task = number
            session.task_action = None
            try:
                with goals.metered(store, number):
                    yield number
            except BaseException:
                cancelled = session.task_action == "/cancel"
                update(store, number, "cancelled" if cancelled else "paused")
                session.verified = None
                if cancelled:
                    print(
                        t(
                            "  Task {number} cancelled. Saved changes retained.",
                            number=number,
                        )
                    )
                else:
                    print(
                        t(
                            "  Task {number} paused · /continue {number} · /tasks",
                            number=number,
                        )
                    )
                raise
            else:
                if session.task_action == "/cancel":
                    update(store, number, "cancelled")
                    print(
                        t(
                            "  Task {number} cancelled. Saved work retained.",
                            number=number,
                        )
                    )
                elif session.task_action == "/pause":
                    update(store, number, "paused")
                    print(
                        t("  Task {number} paused · /continue {number}", number=number)
                    )
                else:
                    update(
                        store, number, "pending" if session.pending() else "completed"
                    )
                session.task_action = None
            finally:
                session.task_id = None
        goals.finish(store, number)
    finally:
        if creating and db.in_transaction:
            db.rollback()


def pick(store, arg, action):
    if arg:
        if not arg.isascii() or not arg.isdigit() or len(arg) > 18:
            raise ValueError(f"Use /{action} [task number].")
        return find(store, int(arg))
    condition = (
        """EXISTS (SELECT 1 FROM batches b JOIN changes c ON c.id=b.change_id
              WHERE c.project=t.project AND c.chat=t.chat AND c.state='applied'
              AND b.batch='task:'||t.id)"""
        if action == "rollback"
        else "state IN ('running','pending','paused')"
    )
    row = store.db.execute(
        f"SELECT * FROM tasks t WHERE project=? AND {condition} ORDER BY id DESC LIMIT 1",
        (store.key,),
    ).fetchone()
    if not row:
        raise ValueError("No matching task. Check /tasks.")
    return row


def command(session, action, arg, confirm, changes):
    store = session.store
    if action == "tasks":
        if arg and (
            not arg.isascii() or not arg.isdigit() or len(arg) > 8 or int(arg) < 1
        ):
            raise ValueError("Use /tasks [page].")
        page = int(arg or 1)
        rows = store.db.execute(
            "SELECT * FROM tasks WHERE project=? ORDER BY id DESC LIMIT 21 OFFSET ?",
            (store.key, 20 * (page - 1)),
        ).fetchall()
        if not rows:
            print(t("  No tasks on this page."))
            return
        for row in rows[:20]:
            label = " ".join(clean(row["prompt"]).split())[:70]
            print(
                t(
                    "  {id} · {row} · {step} · chat {value} · {label}",
                    id=row["id"],
                    row=status(row),
                    step=row["step"],
                    value=row["chat"] or "–",
                    label=label,
                )
            )
        if len(rows) > 20:
            print(t("  /tasks {value} for more", value=page + 1))
        print(t("  /continue [id] · /cancel [id] · /rollback [id]"))
        return

    row = pick(store, arg, action)
    number = row["id"]
    if action == "continue":
        resume(session, row, confirm, changes)
        return
    with lease(number) as acquired:
        if not acquired:
            raise ValueError("Task is running in another terminal.")
        row = find(store, number)
        if action == "cancel":
            if row["state"] not in ("running", "pending", "paused"):
                raise ValueError("This task has already ended.")
            update(store, number, "cancelled")
            if store.id == row["chat"]:
                session.verified = None
            print(
                t(
                    "  Task {number} cancelled. Saved proposals and writes retained.",
                    number=number,
                )
            )
            return
        if session.pending() or session.mode == "plan":
            raise ValueError(
                "Resolve pending edits or /pause first. Leave plan mode to roll back."
            )
        if row["chat"] is None:
            raise ValueError("This task has no saved writes.")
        writes = store.db.execute(
            """SELECT c.* FROM changes c JOIN batches b ON c.id=b.change_id
               WHERE c.project=? AND c.chat=? AND b.batch=? AND c.state='applied'
               ORDER BY c.id DESC""",
            (store.key, row["chat"], f"task:{number}"),
        ).fetchall()
        if not writes:
            raise ValueError("This task has no active writes.")
        if store.id != row["chat"]:
            session.resume(str(row["chat"]))
        print(t("  Roll back task {number}", number=number))
        session.undo_batch(writes)


def resume(session, row, confirm, changes):
    store = session.store
    if session.pending() and (
        store.id != row["chat"] or proposal_id(session.history) != row["id"]
    ):
        raise ValueError("Use /pause to keep the current proposal first.")
    if session.mode == "plan" and not row["readonly"]:
        raise ValueError("Leave plan mode before continuing edits.")
    with execute(session, row["prompt"], row["readonly"], row["id"]) as number:
        row = find(store, number)
        if row["chat"] is None:
            if store.id is not None or session.history:
                session.start_fresh(choose=False)
        elif store.id != row["chat"]:
            session.resume(str(row["chat"]))
        store.check_revision()
        # Never restore direct mode, remote destinations or old test grants.
        from continuum_code.core.onboarding import preferred_model

        session.verified = None
        session.mode = "plan" if row["readonly"] else "isolated"
        session.model = preferred_model()
        print(
            t(
                "  Task {number} · {step} · {mode}",
                number=number,
                step=row["step"],
                mode=session.mode,
            )
        )
        if row["step"] == "team":
            from continuum_code.agents.team import resume_team
            from continuum_code.core.task_resources import routed

            with routed(session, "team"):
                resume_team(session, number, confirm, changes)
            return
        if row["step"] == "generate":
            if store.rev != row["revision"] or session.pending():
                raise ValueError("Chat changed. Review /history and start a new task.")
            if "[REDACTED]" in row["prompt"]:
                raise ValueError(
                    "Sensitive prompt withheld. Start a new task without credentials."
                )
            session.run(row["prompt"], read_only=bool(row["readonly"]))
            return
        if not session.pending() or proposal_id(session.history) != number:
            raise ValueError("Proposal changed. Check /history and /diff.")
        session.resume_proposal()
