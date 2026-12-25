"""Share queued fleet jobs among computers that each have their own permission.

A permission names one registered server, one model and the files it may read. A
free machine takes the next job it may read. If it goes silent its job returns to
the queue for another machine, and only the first saved result counts.
"""

import json
import secrets
import time
from contextlib import closing
from dataclasses import asdict, dataclass, replace

from continuum_code.agents import fleet, fleet_workers
from continuum_code.agents import fleet_queue as queue
from continuum_code.core import activity, desktop, task_resources
from continuum_code.integrations.nodes import node_registry, node_transport
from continuum_code.models import providers
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, redact, snapshot

LIMIT = 4
STRIKES = 2


def label(name):
    return (
        (t("This Mac") if desktop.MAC else t("This computer"))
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
            endpoint = queue._decode(model)
            scope = json.loads(paths)
            if (
                queue.machine(endpoint) != name
                or not isinstance(scope, list)
                or not scope
                or not all(_valid_path(p) for p in scope)
            ):
                raise ValueError
            found[name] = (endpoint, tuple(scope))
        except (ValueError, TypeError, RecursionError):
            raise ValueError(
                f"Damaged permission. Use /fleet deny {clean(name)}"
            ) from None
    return found


def _valid_path(path):
    return (
        isinstance(path, str)
        and path.isprintable()
        and (
            path == "." or all(part not in ("", ".", "..") for part in path.split("/"))
        )
    )


def covers(paths, name):
    return any(p == "." or name == p or name.startswith(p + "/") for p in paths)


def _address(model):
    if not model.node:
        return t("stays on this computer")
    plain = t(" · plaintext HTTP") if model.node.url.startswith("http:") else " · HTTPS"
    return model.node.url + plain


def outdated(session):
    """Return (name, model, paths, problem) for machines that need permission again."""
    found = []
    registered = node_registry.nodes(session.store.db)
    for name, (model, paths) in allowed(session.store).items():
        problem = ""
        if model.node and node_registry.unencrypted(model.node):
            problem = "Fleet requires HTTPS or numeric loopback."
        elif model.node and registered.get(model.node.name) != model.node:
            problem = "Node registration changed."
        if problem or _grant(session.store, name) is None:
            found.append((name, model, paths, problem))
    return found


def _renew(session, yes):
    """Give the same machines the same files again, after one question."""
    waiting = outdated(session)
    if not waiting:
        raise ValueError("Name the files or folders · /fleet allow src")
    ready = [row for row in waiting if not row[3]]
    for name, model, paths, problem in waiting:
        print(f"  {label(name)} · {clean(model)} · {_address(model)}")
        print(t("    Files ·"), ", ".join(map(clean, paths)))
        if problem:
            print(f"    × {said(problem)}")
            print("    " + _advice(name, model))
    if not ready:
        print(t("  No permission can be renewed yet."))
        return
    if not yes(
        t(
            "Let {names} receive fleet jobs about those files again? Files added there later count too.",
            names=", ".join(label(row[0]) for row in ready),
        )
    ):
        return
    with session.store.db as db:
        db.execute("BEGIN IMMEDIATE")
        now = allowed(session.store)
        for name, model, paths, _ in ready:
            fleet._target(session, model)
            if now.get(name) != (model, paths):
                raise ValueError("Permission expired. Use /fleet allow again.")
            db.execute(
                "INSERT OR REPLACE INTO fleet_grants(project,machine,generation) VALUES(?,?,?)",
                (session.store.key, name, secrets.token_hex(16)),
            )
            queue.event(session.store, "allowed", name=name)
    print(t("  Renewed ·"), ", ".join(label(row[0]) for row in ready))


def _advice(name, model):
    """The next step for a machine that cannot receive jobs."""
    if model.node and node_registry.unencrypted(model.node):
        return t(
            "Your files would cross the network without encryption. Use its https:// address, or an SSH tunnel to 127.0.0.1. /help machines has the steps."
        )
    return t(
        "It changed since you allowed it. /nodes connect {name}, then /fleet allow FILE or FOLDER.",
        name=clean(name),
    )


def allow(session, text, yes):
    if not text:
        return _renew(session, yes)
    model = queue._model(session.model)
    fleet._target(session, model)
    paths = sorted({word.removesuffix("/") for word in text.split()})
    if not all(_valid_path(p) for p in paths):
        raise ValueError("Use a project-relative path or an explicit dot.")
    names = snapshot(session.root)
    for path in paths:
        if not any(covers([path], name) for name in names):
            raise ValueError(f"No readable file in {clean(path)}.")
    name = queue.machine(model)
    count = sum(covers(paths, n) for n in names)
    print(f"  {label(name)} · {clean(model)} · {_address(model)}")
    if not yes(
        t(
            "Let {name} receive fleet jobs about {value}? That is {count} file(s) now, and any added there later.",
            name=label(name),
            value=", ".join(map(clean, paths)),
            count=count,
        )
    ):
        return
    queue.ensure_machines(session.store.db)
    with session.store.db as db:
        db.execute("BEGIN IMMEDIATE")
        fleet._target(session, model)
        db.execute(
            "INSERT OR REPLACE INTO fleet_machines VALUES(?,?,?,?)",
            (session.store.key, name, json.dumps(asdict(model)), json.dumps(paths)),
        )
        db.execute(
            "INSERT OR REPLACE INTO fleet_grants(project,machine,generation) VALUES(?,?,?)",
            (session.store.key, name, secrets.token_hex(16)),
        )
        queue.event(session.store, "allowed", name=name)
    print(
        t("  Allowed ·"),
        label(name),
        t("· /fleet deny"),
        clean(name),
        t("to take it back"),
    )


def deny(session, name):
    queue.ensure_machines(session.store.db)
    with session.store.db as db:
        if not db.execute(
            "DELETE FROM fleet_machines WHERE project=? AND machine=? COLLATE NOCASE",
            (session.store.key, name),
        ).rowcount:
            raise ValueError("That machine has no permission here.")
        db.execute(
            "DELETE FROM fleet_grants WHERE project=? AND machine=? COLLATE NOCASE",
            (session.store.key, name),
        )
        queue.event(session.store, "revoked", name=name)
    print(t("  Permission removed. What it already received cannot be taken back."))


def _grant(store, name):
    return store.db.execute(
        "SELECT generation,status,at,latency FROM fleet_grants WHERE project=? AND machine=?",
        (store.key, name),
    ).fetchone()


def _require(session, name, assignment, generation):
    store = session.store
    fleet._target(session, assignment[0])
    row = _grant(store, name)
    if (
        not row
        or row["generation"] != generation
        or allowed(store).get(name) != assignment
    ):
        raise ValueError("Permission expired. Use /fleet allow again.")


def _mark(store, name, generation, status, elapsed=None):
    with store.db as db:
        db.execute(
            """UPDATE fleet_grants SET status=?,at=?,latency=?
               WHERE project=? AND machine=? AND generation=?""",
            (status, time.time(), elapsed, store.key, name, generation),
        )
        queue.event(store, status, name=name)


def log(store, number):
    queue.ensure_machines(store.db)
    rows = store.db.execute(
        """SELECT at,job,machine,action FROM fleet_events WHERE project=? AND (? IS NULL OR job=?)
           ORDER BY id DESC LIMIT 100""",
        (store.key, number, number),
    ).fetchall()
    for stamp, job, name, action in reversed(rows):
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stamp))
        print(
            " ",
            when,
            f"#{job}" if job else "-",
            label(name) if name else "-",
            clean(said(action)),
        )
    if not rows:
        print(t("  No matching fleet activity."))


def machines(session):
    permitted = allowed(session.store)
    waiting = {name: problem for name, _, _, problem in outdated(session)}
    for name, (model, paths) in permitted.items():
        print(f"  {label(name)} · {clean(model)} · {_address(model)}")
        if waiting.get(name):
            print(t("    Receives no jobs ·"), said(waiting[name]))
            print("    " + _advice(name, model))
            continue
        row = _grant(session.store, name)
        if row is None:
            print(t("    Permission expired · /fleet allow renews it"))
            continue
        print(t("    May receive ·"), ", ".join(map(clean, paths)))
        status = said(row["status"])
        if row["at"] is not None:
            age = max(0, int(time.time() - row["at"]))
            status += t(" · {age} s ago", age=age) + (t(" · old") if age > 60 else "")
        if row["latency"] is not None:
            status += f" · {row['latency'] * 1000:.0f} ms"
        print(t("    Last observation ·"), clean(status))
    for name in node_registry.nodes(session.store.db):
        if name not in permitted:
            print(t("  {name} · registered, receives no fleet jobs", name=clean(name)))
    print(t("  Select a model, then /fleet allow FILE or FOLDER · /fleet deny MACHINE"))


def data(session, name):
    """List what left for each machine. File text is never stored here."""
    queue.ensure_machines(session.store.db)
    found = session.store.db.execute(
        "SELECT * FROM fleet_sent WHERE project=? AND (?='' OR machine=? COLLATE NOCASE)"
        " ORDER BY id DESC LIMIT 100",
        (session.store.key, name, name),
    ).fetchall()
    if not found:
        print(t("  No fleet job was sent from this project yet."))
        return
    for row in reversed(found):
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["at"]))
        print(
            t(
                "  {stamp} · {machine} · #{job} · {value} · {bytes} bytes · {outcome}",
                stamp=stamp,
                machine=label(row["machine"]),
                job=row["job"],
                value=", ".join(map(clean, json.loads(row["paths"]))),
                bytes=row["bytes"],
                outcome=said(row["outcome"]),
            )
        )


# Share ------------------------------------------------------------------------


def _sources(job, by_id):
    """Every file whose text can reach a job, also through earlier reports."""
    visited, todo = set(), [job.id]
    while todo:
        number = todo.pop()
        if number not in visited:
            visited.add(number)
            todo.extend(by_id[number].deps)
    return {by_id[number].path for number in visited}


@dataclass(frozen=True)
class _Attempt:
    name: str
    job: queue.Job
    source: str
    row: int
    token: str
    started: float


class _Share:
    def __init__(self, session, machines, remaining):
        self.session = session
        self.store = session.store
        self.machines = machines
        self.remaining = remaining
        self.completed = 0
        options = session.preferences.options
        self.capacity = (
            1 if options["workers"] == "single" or options["low_power"] else LIMIT
        )
        self.tried = {number: set() for number in remaining}
        self.strikes = dict.fromkeys(machines, 0)
        self.latency = {name: observation[2] for name, observation in machines.items()}
        self.deadlines = {}
        self.dispatched = set()
        self.busy = set()
        self.sent = {}

    def _require(self, name):
        assignment, generation, _ = self.machines[name]
        _require(self.session, name, assignment, generation)

    def _mark(self, name, status, elapsed=None):
        _mark(self.store, name, self.machines[name][1], status, elapsed)

    def _next(self, name, by_id):
        (model, paths), _, _ = self.machines[name]
        try:
            self._require(name)
        except ValueError:
            self.strikes[name] = STRIKES
            self._mark(name, "blocked")
            print(t("  {name} blocked · check /fleet machines", name=label(name)))
            return None
        for number in sorted(self.remaining):
            job = by_id[number]
            if (
                number in self.sent
                or name in self.tried[number]
                or len(self.tried[number]) >= 2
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
                    self._require(name)
                    queue.start(self.store, number, model)
            except ValueError as exc:
                with self.store.db:
                    queue.event(self.store, "not sent", number, name)
                print(
                    t(
                        "  #{number} not sent · {value}",
                        number=number,
                        value=redact(clean(said(exc)))[:200],
                    )
                )
                continue
            row = queue.sent(
                self.store, job, request[2], _sources(job, by_id), shared=True
            )
            token = secrets.token_hex(16)
            now = time.monotonic()
            # The second machine gets its own time. A job has two attempts at most.
            self.deadlines[number] = now + fleet_workers.allowance(model)
            self.sent[number] = _Attempt(name, job, source, row, token, now)
            self.busy.add(name)
            self._mark(name, "busy")
            print(f"  → #{number} {job.role} {clean(job.path)} · {label(name)}")
            return (*request, token)
        return None

    def pull(self):
        """No speculative copies. Prefer idle, responsive machines with fewer failures."""
        by_id = {job.id: job for job in queue.jobs(self.store)}
        requests = []
        meter = task_resources.current.get()
        for name in sorted(
            self.machines, key=lambda n: (self.strikes[n], self.latency[n], n)
        ):
            if len(self.busy) >= self.capacity or (
                meter and meter.used + len(requests) >= meter.calls
            ):
                break
            if name in self.busy or self.strikes[name] >= STRIKES:
                continue
            if request := self._next(name, by_id):
                requests.append(request)
        return requests

    def before_launch(self, request):
        """Recheck each destination after selection, just before worker launch."""
        number = request[0]
        attempt = self.sent[number]
        self._require(attempt.name)
        if number in queue.stopped(self.store):
            raise ValueError("Cancelled before launch.")
        fleet._source(self.session, attempt.job)
        if time.monotonic() >= self.deadlines[number]:
            raise ValueError("Job deadline reached.")
        self.dispatched.add(attempt.token)
        return self.deadlines[number]

    def _stop(self, attempt):
        if attempt.token not in self.dispatched:
            return
        fleet.stop_attempt(
            self.session,
            attempt.job,
            attempt.token,
            lambda: self._require(attempt.name),
        )

    def _retire(self, attempt, interrupted=False):
        number, name = attempt.job.id, attempt.name
        stopped = queue.retire(self.store, attempt.row)
        self.sent.pop(number)
        self.busy.remove(name)
        if stopped or interrupted:
            if stopped:
                self.remaining.difference_update(stopped)
            else:
                queue.fail(self.store, number)
            status = "cancelled" if stopped else "interrupted"
            queue.received(self.store, attempt.row, status)
            self._mark(name, status)
            self._stop(attempt)
            return True
        return False

    def receive(self, number, result, token, changes):
        attempt = self.sent.get(number)
        if attempt is None or attempt.token != token:
            with self.store.db:
                queue.event(self.store, "late answer ignored", number)
            return
        if self._retire(attempt):
            return
        name = attempt.name
        elapsed = time.monotonic() - attempt.started
        silent = isinstance(result, dict) and "error" in result
        try:
            self._require(name)
            fleet._save_result(
                self.session, attempt.job, attempt.source, result, changes
            )
        except (ValueError, KeyError, TypeError, OSError, RecursionError) as exc:
            queue.fail(self.store, number)
            outcome = "no answer" if silent else "rejected"
            if attempt.token not in self.dispatched:
                outcome = "not sent"
            print(f"  #{number} · {label(name)} · {redact(clean(said(exc)))[:200]}")
            # A job that never left says nothing about the machine.
            self.strikes[name] += attempt.token in self.dispatched
            if outcome != "not sent" and self.strikes[name] == STRIKES:
                print(
                    t(
                        "  {name} set aside until the next /fleet share",
                        name=label(name),
                    )
                )
        else:
            outcome = "answered"
            self.completed += 1
            self.remaining.discard(number)
            self.strikes[name] = 0
            self.latency[name] = elapsed
        queue.received(self.store, attempt.row, outcome)
        self._mark(name, outcome, elapsed)
        if silent and result.get("timeout") is True:
            self._stop(attempt)

    def close(self):
        for attempt in list(self.sent.values()):
            self._retire(attempt, interrupted=True)


def _reachable(session, machines):
    ready = {}
    for name, assignment in machines.items():
        model, _ = assignment
        row = _grant(session.store, name)
        generation = row["generation"] if row else None
        started = time.monotonic()
        try:
            _require(session, name, assignment, generation)
            names = (
                node_transport.models(model.node)
                if model.node
                else providers.models(model.provider)
            )
            _require(session, name, assignment, generation)
            if model.name not in names:
                raise ValueError("its model is not available")
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            _mark(session.store, name, generation, "unavailable")
            print(
                t(
                    "  {name} not used · {value}",
                    name=label(name),
                    value=redact(clean(said(exc)))[:160],
                )
            )
        else:
            elapsed = time.monotonic() - started
            _mark(session.store, name, generation, "ready", elapsed)
            ready[name] = assignment, generation, elapsed
            print(
                t(
                    "  {name} ready · {value:.0f} ms",
                    name=label(name),
                    value=elapsed * 1000,
                )
            )
    return ready


def heartbeat(session, name, yes):
    targets = {
        k: v
        for k, v in allowed(session.store).items()
        if not name or k.casefold() == name.casefold()
    }
    if not targets or len(targets) > LIMIT:
        raise ValueError("Choose an allowed machine · /fleet machines")
    for key, (model, _) in targets.items():
        print(f"  {label(key)} · {_address(model)}")
    if yes(t("Check model catalogs now? No project contents will be sent.")):
        _reachable(session, targets)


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
    task_resources.preflight(1)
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
            print(
                t(
                    "    may take #{id} {role} · {files} · {goal}",
                    id=job.id,
                    role=job.role,
                    files=files,
                    goal=clean(job.goal),
                )
            )
    for number in sorted(remaining - reach):
        print(
            t("  #{number} stays queued · no machine may read its files", number=number)
        )
    if not reach:
        raise ValueError("Give a machine access with /fleet allow.")
    if meter := task_resources.current.get():
        print(
            t(
                "  Up to {value} attempts this run · unfinished jobs stay queued",
                value=meter.calls - meter.used,
            )
        )
    if not yes(
        t(
            "Send {reach} job(s) to these machines? Each job includes its file, its goal and short reports of the jobs before it. Check catalogs, use one alternate on failure and send stop IDs on timeout or cancellation?",
            reach=len(reach),
        )
    ):
        return
    ready = _reachable(session, permitted)
    if not ready:
        raise ValueError("No machine answered. Every job is still in the queue.")
    run = _Share(session, ready, set(reach))
    activity.role("fleet share")
    try:
        with (
            console_view.working(t("Fleet · ") + ", ".join(map(label, ready))),
            closing(
                fleet_workers.stream(
                    run.pull, lambda: queue.stopped(store), run.before_launch
                )
            ) as results,
        ):
            for number, result, token in results:
                run.receive(number, result, token, changes)
    finally:
        run.close()
    done = run.completed
    print(
        t(
            "  {done}/{reach} done · unverified reports · originals unchanged · /fleet stage",
            done=done,
            reach=len(reach),
        )
    )
    if run.remaining:
        left = ", ".join(f"#{n}" for n in sorted(run.remaining))
        print(
            t(
                "  Still in the queue · {left} · /fleet share tries them again",
                left=left,
            )
        )
