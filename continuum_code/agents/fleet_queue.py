"""Project-local fleet checkpoints. The coordinator holds lock() across a run."""

import fcntl
import hashlib
import json
import os
import re
import time
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass, replace

from continuum_code.integrations.nodes import node_registry
from continuum_code.memory import storage
from continuum_code.models.providers import LOCAL, Model, usable_model
from continuum_code.security.exclusions import canonical
from continuum_code.workspace.workspace import PROTECTED, clean, has_secret, safe_name

ROLES = (
    "architect",
    "planner",
    "developer",
    "reviewer",
    "tester",
    "security",
    "documentation",
)
WRITERS = frozenset(("developer", "documentation"))
LIMIT = 24
MESH_LIMIT = 50
HERE = "local"
_PENDING = ("queued", "running", "failed")
_COMPLETE = ("done", "staged")


@dataclass(frozen=True)
class Job:
    id: int
    role: str
    model: Model
    path: str
    goal: str
    digest: str
    deps: tuple[int, ...]
    state: str
    reply: str = ""
    proposed: str | None = None


def _ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_jobs(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, role TEXT NOT NULL,
        model TEXT NOT NULL, path TEXT NOT NULL, goal TEXT NOT NULL,
        digest TEXT NOT NULL, deps TEXT NOT NULL, state TEXT NOT NULL,
        reply TEXT NOT NULL DEFAULT '', proposed TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS project_fleet ON fleet_jobs(project,id)")


class Busy(ValueError):
    """Another coordinator owns the queue. Only a stop request may proceed."""


def event(store, action, job=None, name=None):
    """Called inside the state change transaction. No prompt, key or reply."""
    store.db.execute(
        "INSERT INTO fleet_events(project,at,action,job,machine) VALUES(?,?,?,?,?)",
        (store.key, time.time(), action, job, name),
    )


@contextmanager
def lock(store):
    """Only the lock owner may recover interrupted jobs. Never hold SQLite during inference."""
    name = hashlib.sha256(store.key.encode()).hexdigest()
    path = storage.home() / f"fleet-{name}.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy("Fleet is running in another terminal.") from None
        _ensure(store.db)
        ensure_machines(store.db)
        with store.db as db:
            # Recover a coordinator crash without losing an accepted stop request.
            db.execute("BEGIN IMMEDIATE")
            for number in stopped(store):
                cancel(store, number, in_transaction=True)
            db.execute("DELETE FROM fleet_active WHERE project=?", (store.key,))
            db.execute(
                "UPDATE fleet_sent SET outcome='interrupted' WHERE project=? AND outcome='sent'",
                (store.key,),
            )
            for (number,) in db.execute(
                "SELECT id FROM fleet_jobs WHERE project=? AND state='running'",
                (store.key,),
            ):
                event(store, "interrupted", number)
            store.db.execute(
                "UPDATE fleet_jobs SET state='failed' WHERE project=? AND state='running'",
                (store.key,),
            )
        yield


def _model(model):
    if (
        not isinstance(model, Model)
        or model.node is not None
        and not isinstance(model.node, node_registry.Node)
        or not usable_model(model.name)
        or has_secret(model.name)
    ):
        raise ValueError("Invalid fleet model.")
    if model.node is None:
        if model.provider not in LOCAL:
            raise ValueError("Fleet requires a local model or a registered node.")
        return model
    return replace(model, node=node_registry.validate(model.node))


def _decode(value):
    data = json.loads(value)
    if not isinstance(data, dict) or data.keys() != Model.__dataclass_fields__.keys():
        raise ValueError
    node = data["node"]
    if node is not None:
        if (
            not isinstance(node, dict)
            or node.keys() != node_registry.Node.__dataclass_fields__.keys()
        ):
            raise ValueError
        data["node"] = node_registry.Node(**node)
    return _model(Model(**data))


def _validate(job, earlier):
    if (
        job.role not in ROLES
        or not isinstance(job.path, str)
        or not safe_name(job.path)
        or job.role in WRITERS
        and PROTECTED.search(job.path)
        or not isinstance(job.goal, str)
        or not job.goal.strip()
        or len(job.goal) > 8192
        or clean(job.goal) != job.goal
        or has_secret(job.goal)
        or not isinstance(job.digest, str)
        or not re.fullmatch("[a-f0-9]{64}", job.digest)
        or job.state not in (*_PENDING, *_COMPLETE, "cancelled")
    ):
        raise ValueError("Invalid fleet job.")
    if (
        any(type(i) is not int or i not in earlier for i in job.deps)
        or len(set(job.deps)) != len(job.deps)
        or job.state != "cancelled"
        and any(earlier[i].state == "cancelled" for i in job.deps)
    ):
        raise ValueError("Dependencies must be distinct earlier jobs in this project.")
    if job.state in _COMPLETE:
        if (
            not isinstance(job.reply, str)
            or not job.reply.strip()
            or len(job.reply) > 100000
            or clean(job.reply) != job.reply
            or has_secret(job.reply)
            or (job.role in WRITERS) != (job.proposed is not None)
            or job.state == "staged"
            and job.role not in WRITERS
            or job.proposed is not None
            and (
                not isinstance(job.proposed, str)
                or "\0" in job.proposed
                or len(job.proposed.encode()) > 100000
                or has_secret(job.proposed)
            )
        ):
            raise ValueError("Invalid fleet result.")
    elif job.reply != "" or job.proposed is not None:
        raise ValueError("Unexpected fleet result.")


def jobs(store) -> list[Job]:
    _ensure(store.db)
    result = {}
    rows = store.db.execute(
        """SELECT id,role,model,path,goal,digest,deps,state,reply,proposed
           FROM fleet_jobs WHERE project=? ORDER BY id""",
        (store.key,),
    )
    try:
        for (
            number,
            role,
            model,
            path,
            goal,
            digest,
            deps,
            state,
            reply,
            proposed,
        ) in rows:
            deps = json.loads(deps)
            if not isinstance(deps, list) or number <= 0:
                raise ValueError
            job = Job(
                number,
                role,
                _decode(model),
                path,
                goal,
                digest,
                tuple(deps),
                state,
                reply,
                proposed,
            )
            _validate(job, result)
            result[number] = job
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid stored fleet job.") from None
    return list(result.values())


def add(store, role, model, path, goal, digest, deps=()) -> Job:
    earlier = {job.id: job for job in jobs(store)}
    job = Job(0, role, _model(model), path, goal, digest, tuple(deps), "queued")
    _validate(job, earlier)
    active = [
        j
        for j in earlier.values()
        if j.state in _PENDING or j.state == "done" and j.role in WRITERS
    ]
    ensure_machines(store.db)
    shared = store.db.execute(
        "SELECT 1 FROM fleet_grants WHERE project=? LIMIT 1", (store.key,)
    ).fetchone()
    if len(active) >= (MESH_LIMIT if shared else LIMIT):
        raise ValueError("Fleet queue full. Finish or cancel a job.")
    if role in WRITERS and any(
        j.role in WRITERS and canonical(path) == canonical(j.path) for j in active
    ):
        raise ValueError("Another fleet writer already owns this file.")
    with store.db:
        number = store.db.execute(
            """INSERT INTO fleet_jobs(project,role,model,path,goal,digest,deps,state)
               VALUES(?,?,?,?,?,?,?,'queued')""",
            (
                store.key,
                role,
                json.dumps(asdict(job.model)),
                path,
                goal,
                digest,
                json.dumps(job.deps),
            ),
        ).lastrowid
        event(store, "queued", number, machine(model))
    return replace(job, id=number)


def _find(items, number, states):
    if type(number) is not int or number not in items:
        raise ValueError("Unknown fleet job in this project.")
    if items[number].state not in states:
        raise ValueError("Invalid fleet job transition.")
    return items[number]


def _change(store, number, allowed, state, reply="", proposed=None, model=None):
    items = {j.id: j for j in jobs(store)}
    job = _find(items, number, allowed)
    # A signal may arrive between saving a result and retiring its worker.
    if state == "failed" and job.state != "running":
        return job
    if any(items[i].state not in _COMPLETE for i in job.deps):
        raise ValueError("Fleet dependencies are incomplete.")
    model = _model(model or job.model)
    updated = replace(job, state=state, reply=reply, proposed=proposed, model=model)
    _validate(updated, items)
    with store.db:
        store.db.execute(
            "UPDATE fleet_jobs SET state=?,reply=?,proposed=?,model=? WHERE project=? AND id=?",
            (state, reply, proposed, json.dumps(asdict(model)), store.key, number),
        )
        event(store, state, number, machine(model))
    return updated


def machine(model):
    return model.node.name if model.node else HERE


def ensure_machines(db):
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_machines(
        project TEXT NOT NULL, machine TEXT NOT NULL, model TEXT NOT NULL,
        paths TEXT NOT NULL, PRIMARY KEY(project,machine))""")
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_sent(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, job INTEGER NOT NULL,
        machine TEXT NOT NULL, paths TEXT NOT NULL, bytes INTEGER NOT NULL,
        at REAL NOT NULL, outcome TEXT NOT NULL)""")

    db.execute("""CREATE TABLE IF NOT EXISTS fleet_events(
        id INTEGER PRIMARY KEY, project TEXT NOT NULL, at REAL NOT NULL,
        action TEXT NOT NULL, job INTEGER, machine TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_active(
        project TEXT NOT NULL, job INTEGER NOT NULL, dispatch INTEGER NOT NULL,
        stop INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(project,job))""")
    db.execute("""CREATE TABLE IF NOT EXISTS fleet_grants(
        project TEXT NOT NULL, machine TEXT NOT NULL, generation TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'unchecked', at REAL, latency REAL,
        PRIMARY KEY(project,machine))""")
    # An old grant must not come back even if the same name and URL are reused.
    node_registry._ensure(db)
    for operation in ("DELETE", "UPDATE"):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS fleet_scope_{operation}
            AFTER {operation} ON fleet_machines BEGIN
            DELETE FROM fleet_grants WHERE project=OLD.project AND machine=OLD.machine;
            END""")
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS fleet_revoke_{operation}
            AFTER {operation} ON inference_nodes BEGIN
            DELETE FROM fleet_grants WHERE machine=OLD.name COLLATE NOCASE AND machine!='local';
            END""")


def request_stop(store, number):
    """A second terminal may signal a particular in-flight attempt, never own it."""
    ensure_machines(store.db)
    with store.db as db:
        if not db.execute(
            "UPDATE fleet_active SET stop=1 WHERE project=? AND job=?",
            (store.key, number),
        ).rowcount:
            raise Busy("No matching active shared job. Check /fleet list.")
        event(store, "stop requested", number)


def stopped(store):
    return {
        row[0]
        for row in store.db.execute(
            "SELECT job FROM fleet_active WHERE project=? AND stop=1", (store.key,)
        )
    }


def retire(store, dispatch):
    """Close the stop window atomically. A stop already received beats an answer."""
    with store.db as db:
        result = db.execute(
            "DELETE FROM fleet_active WHERE project=? AND dispatch=? RETURNING stop,job",
            (store.key, dispatch),
        ).fetchone()
        if result is None:
            raise ValueError("Inactive fleet attempt.")
        return cancel(store, result[1], in_transaction=True) if result[0] else ()


def sent(store, job, messages, paths, *, shared=False):
    """Note which files leave for which machine, before they leave. Never their text."""
    ensure_machines(store.db)
    size = sum(len(m["content"].encode()) for m in messages)
    names = json.dumps(sorted(paths))
    with store.db as db:
        dispatch = db.execute(
            """INSERT INTO fleet_sent(project,job,machine,paths,bytes,at,outcome)
               VALUES(?,?,?,?,?,?,'sent')""",
            (store.key, job.id, machine(job.model), names, size, time.time()),
        ).lastrowid
        if shared:
            db.execute(
                "INSERT INTO fleet_active(project,job,dispatch) VALUES(?,?,?)",
                (store.key, job.id, dispatch),
            )
        event(store, "dispatch", job.id, machine(job.model))
        return dispatch


def received(store, number, outcome):
    with store.db as db:
        row = db.execute(
            """UPDATE fleet_sent SET outcome=? WHERE project=? AND id=? AND outcome='sent'
               RETURNING job,machine""",
            (outcome, store.key, number),
        ).fetchone()
        if row:
            event(store, outcome, *row)


def start(store, id, model=None):
    """Take a job. A shared job also records the machine that works on it."""
    return _change(store, id, ("queued", "failed"), "running", model=model)


def finish(store, id, reply, proposed=None):
    return _change(store, id, ("running",), "done", reply, proposed)


def fail(store, id):
    return _change(store, id, ("running", "failed", "done"), "failed")


def cancel(store, id, *, in_transaction=False):
    items = {j.id: j for j in jobs(store)}
    _find(items, id, (*_PENDING, "done"))
    # Dependencies point backwards, so one pass covers the entire subtree.
    affected = {id}
    for job in items.values():
        if job.state != "cancelled" and affected.intersection(job.deps):
            if job.state == "staged":
                raise ValueError("A dependent fleet job is already staged.")
            affected.add(job.id)
    with nullcontext() if in_transaction else store.db:
        store.db.executemany(
            "UPDATE fleet_jobs SET state='cancelled',reply='',proposed=NULL WHERE project=? AND id=?",
            ((store.key, i) for i in affected),
        )
        for number in sorted(affected):
            event(store, "cancelled", number)
    return tuple(sorted(affected))


def staged(store, ids, *, in_transaction=False):
    items = {j.id: j for j in jobs(store)}
    ids = tuple(ids)
    for number in ids:
        if _find(items, number, ("done",)).role not in WRITERS:
            raise ValueError("Only completed fleet writers can be staged.")
    with nullcontext() if in_transaction else store.db:
        store.db.executemany(
            "UPDATE fleet_jobs SET state='staged' WHERE project=? AND id=?",
            ((store.key, i) for i in ids),
        )
        for number in ids:
            event(store, "staged", number)
