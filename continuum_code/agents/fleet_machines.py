"""Share queued fleet jobs among computers that each have their own permission.

A permission names one registered server, one model and the files it may read. A
free machine takes the next job it may read. If it goes silent its job returns to
the queue for another machine, and only the first saved result counts.
"""

import json
import time
from contextlib import closing
from dataclasses import asdict, replace

from continuum_code.agents import fleet, fleet_workers
from continuum_code.agents import fleet_queue as queue
from continuum_code.core import activity, desktop, task_resources
from continuum_code.integrations.nodes import node_registry
from continuum_code.models import providers
from continuum_code.terminal import console_view
from continuum_code.workspace.workspace import clean, redact, snapshot

LIMIT = 4
STRIKES = 2


def label(name):
    return (
        ("This Mac" if desktop.MAC else "This computer")
        if name == queue.HERE
        else clean(name)
    )


def allowed(store):
    """Return {machine: (model, paths)} for this project."""
    queue.ensure_machines(store.db)
    found = {}
    for name, model, paths in store.db.execute(
        "SELECT machine,model,paths FROM fleet_machines WHERE project=? ORDER BY machine",
        (store.key,),
    ):
        try:
            found[name] = (queue._decode(model), tuple(json.loads(paths)))
        except (ValueError, TypeError, RecursionError):
            raise ValueError(
                f"Damaged permission. Use /fleet deny {clean(name)}"
            ) from None
    return found


def covers(paths, name):
    return any(p == "." or name == p or name.startswith(p + "/") for p in paths)


def _address(model):
    if not model.node:
        return "stays on this computer"
    plain = " · plaintext HTTP" if model.node.url.startswith("http:") else " · HTTPS"
    return model.node.url + plain


def allow(session, text, yes):
    model = queue._model(session.model)
    fleet._target(session, model)
    paths = sorted({word.strip("/") or "." for word in text.split()})
    names = snapshot(session.root)
    for path in paths:
        if not any(covers([path], name) for name in names):
            raise ValueError(f"No readable file in {clean(path)}.")
    if not paths:
        raise ValueError("Name the files or folders · /fleet allow src")
    name = queue.machine(model)
    count = sum(covers(paths, n) for n in names)
    print(f"  {label(name)} · {clean(model)} · {_address(model)}")
    if not yes(
        f"Let {label(name)} receive fleet jobs about {', '.join(map(clean, paths))}? "
        f"That is {count} file(s) now, and any added there later."
    ):
        return
    queue.ensure_machines(session.store.db)
    with session.store.db as db:
        db.execute(
            "INSERT OR REPLACE INTO fleet_machines VALUES(?,?,?,?)",
            (session.store.key, name, json.dumps(asdict(model)), json.dumps(paths)),
        )
    print("  Allowed ·", label(name), "· /fleet deny", clean(name), "to take it back")


def deny(session, name):
    queue.ensure_machines(session.store.db)
    with session.store.db as db:
        if not db.execute(
            "DELETE FROM fleet_machines WHERE project=? AND machine=? COLLATE NOCASE",
            (session.store.key, name),
        ).rowcount:
            raise ValueError("That machine has no permission here.")
    print("  Permission removed. What it already received cannot be taken back.")


def machines(session):
    permitted = allowed(session.store)
    for name, (model, paths) in permitted.items():
        print(f"  {label(name)} · {clean(model)} · {_address(model)}")
        print("    May receive ·", ", ".join(map(clean, paths)))
    for name in node_registry.nodes(session.store.db):
        if name not in permitted:
            print(f"  {clean(name)} · registered, receives no fleet jobs")
    print("  Select a model, then /fleet allow FILE or FOLDER · /fleet deny MACHINE")


def data(session, name):
    """List what left for each machine. File text is never stored here."""
    queue.ensure_machines(session.store.db)
    found = session.store.db.execute(
        "SELECT * FROM fleet_sent WHERE project=? AND (?='' OR machine=? COLLATE NOCASE)"
        " ORDER BY id DESC LIMIT 100",
        (session.store.key, name, name),
    ).fetchall()
    if not found:
        print("  No fleet job was sent from this project yet.")
        return
    for row in reversed(found):
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["at"]))
        print(
            f"  {stamp} · {label(row['machine'])} · #{row['job']} · "
            f"{', '.join(map(clean, json.loads(row['paths'])))} · "
            f"{row['bytes']} bytes · {row['outcome']}"
        )


# Share ------------------------------------------------------------------------


def _sources(job, by_id):
    """Every file whose text can reach a job, also through earlier reports."""
    found, todo = set(), [job]
    while todo:
        item = todo.pop()
        found.add(item.path)
        todo += [by_id[i] for i in item.deps]
    return found


class _Share:
    def __init__(self, session, machines, remaining):
        self.session = session
        self.store = session.store
        self.machines = machines
        self.remaining = remaining
        self.tried = {number: set() for number in remaining}
        self.strikes = dict.fromkeys(machines, 0)
        self.busy = {}
        self.sent = {}

    def _next(self, name, by_id):
        model, paths = self.machines[name]
        for number in sorted(self.remaining):
            job = by_id[number]
            if (
                number in self.sent
                or name in self.tried[number]
                or any(by_id[d].state not in ("done", "staged") for d in job.deps)
                or not all(covers(paths, p) for p in _sources(job, by_id))
            ):
                continue
            self.tried[number].add(name)
            job = replace(job, model=model)
            try:
                source, request = fleet._prepare(self.session, job, by_id)
                with self.store.exclusive():
                    self.store.check_revision()
                    queue.start(self.store, number, model)
            except ValueError as exc:
                # A changed file or a removed node keeps the job in the queue.
                print(f"  #{number} not sent · {redact(clean(exc))[:200]}")
                continue
            row = queue.sent(self.store, job, request[2], _sources(job, by_id))
            self.sent[number] = (name, job, source, row)
            print(f"  → #{number} {job.role} {clean(job.path)} · {label(name)}")
            return request
        return None

    def pull(self):
        """Give each free machine one job."""
        by_id = {job.id: job for job in queue.jobs(self.store)}
        requests = []
        for name in self.machines:
            if name in self.busy or self.strikes[name] >= STRIKES:
                continue
            if request := self._next(name, by_id):
                self.busy[name] = request[0]
                requests.append(request)
        return requests

    def receive(self, number, result, changes):
        name, job, source, row = self.sent.pop(number)
        del self.busy[name]
        silent = "error" in result
        queue.received(self.store, row, "no answer" if silent else "answered")
        try:
            fleet._save_result(self.session, job, source, result, changes)
            self.remaining.discard(number)
            self.strikes[name] = 0
        except (ValueError, KeyError, TypeError) as exc:
            queue.fail(self.store, number)
            print(f"  #{number} · {label(name)} · {redact(clean(exc))[:200]}")
            if silent:
                self.strikes[name] += 1
                if self.strikes[name] == STRIKES:
                    print(f"  {label(name)} set aside until the next /fleet share")

    def close(self):
        for number, (*_, row) in self.sent.items():
            queue.fail(self.store, number)
            queue.received(self.store, row, "interrupted")


def _reachable(session, machines):
    ready = {}
    for name, (model, paths) in machines.items():
        try:
            fleet._target(session, model)
            if model.node:
                from continuum_code.integrations.nodes import node_transport

                names = node_transport.models(model.node)
            else:
                names = providers.models(model.provider)
            if model.name not in names:
                raise ValueError("its model is not available")
        except (OSError, ValueError) as exc:
            print(f"  {label(name)} not used · {redact(clean(exc))[:160]}")
        else:
            ready[name] = (model, paths)
    return ready


def share(session, yes, changes):
    store = session.store
    if session.pending():
        raise ValueError("Resolve pending changes before /fleet share.")
    items = queue.jobs(store)
    by_id = {job.id: job for job in items}
    remaining = {job.id for job in items if job.state in ("queued", "failed")}
    permitted = allowed(store)
    if not remaining or not permitted:
        raise ValueError("Add jobs with /fleet add and machines with /fleet allow.")
    if len(permitted) > LIMIT:
        raise ValueError(f"Use up to {LIMIT} machines. /fleet deny one of them.")
    task_resources.preflight(len(remaining))
    reach = set()
    for name, (model, paths) in permitted.items():
        jobs = [
            by_id[n]
            for n in sorted(remaining)
            if all(covers(paths, p) for p in _sources(by_id[n], by_id))
        ]
        reach |= {job.id for job in jobs}
        print(f"  {label(name)} · {clean(model)} · {_address(model)}")
        for job in jobs:
            files = ", ".join(map(clean, sorted(_sources(job, by_id))))
            print(f"    may take #{job.id} {job.role} · {files} · {clean(job.goal)}")
    for number in sorted(remaining - reach):
        print(f"  #{number} stays queued · no machine may read its files")
    if not reach:
        raise ValueError("Give a machine access with /fleet allow.")
    if not yes(
        f"Send {len(reach)} job(s) to these machines? Each job includes its file, its "
        "goal and short reports of the jobs before it."
    ):
        return
    ready = _reachable(session, permitted)
    if not ready:
        raise ValueError("No machine answered. Every job is still in the queue.")
    run = _Share(session, ready, set(reach))
    activity.role("fleet share")
    try:
        with (
            console_view.working("Fleet · " + ", ".join(map(label, ready))),
            closing(fleet_workers.stream(run.pull)) as results,
        ):
            for number, result in results:
                run.receive(number, result, changes)
    finally:
        run.close()
    done = len(reach) - len(run.remaining)
    print(f"  {done}/{len(reach)} done · originals unchanged · /fleet stage")
    if run.remaining:
        left = ", ".join(f"#{n}" for n in sorted(run.remaining))
        print(f"  Still in the queue · {left} · /fleet share tries them again")
