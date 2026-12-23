"""Kill real sessions at random moments and check that nothing is lost or repeated.

Run `python3 -m tools.soak --minutes 10`. A scripted model edits a disposable
project. Storage, tests in the restricted copy, approvals, writes and recovery are
real. It never contacts a provider and never opens your sessions or projects.
"""

import argparse
import io
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

CHECK = """import unittest
class Check(unittest.TestCase):
    def test_values(self):
        from config import limit
        from report import shown
        self.assertGreater(limit, 0)
        self.assertGreater(shown, 0)
"""
FILES = {"config.py": "limit", "report.py": "shown"}


def session(root):
    from continuum_code.core import app
    from continuum_code.models import providers

    current = app.Session(root)
    current.model = providers.Model()
    return current


def scripted(root):
    """Answer each step from the files the step itself names."""
    from continuum_code.core import task_resources

    texts = {name: (root / name).read_text() for name in FILES}

    def reply(model, messages, **options):
        task_resources.reserve(1, 200)
        name, value = re.findall(r"Set (\S+) to (\d+)", messages[-1]["content"])[-1]
        before, texts[name] = texts[name], f"{FILES[name]} = {value}\n"
        edit = {"file": name, "before": before.strip(), "after": texts[name].strip()}
        return {"reply": "Done", "edits": [edit]}

    return reply


def work(root, seed):
    """Run plans, rollbacks and resumed tasks until the parent kills this process."""
    from continuum_code.agents import goals

    choose = random.Random(seed)
    value = seed % 1_000_000 * 1000
    print("READY", flush=True)
    while True:
        current = session(root)
        store = current.store
        for row in store.db.execute(
            "SELECT id FROM tasks WHERE state IN ('running','pending','paused')"
        ).fetchall():
            with patch("continuum_code.models.providers.ask", scripted(root)):
                try:
                    current.command(f"/continue {row['id']}")
                except ValueError:
                    current = session(root)
                    current.command(f"/cancel {row['id']}")
                    current = session(root)
        for row in store.db.execute(
            "SELECT id FROM goals WHERE state='active'"
        ).fetchall():
            goals.cancel(store, row["id"])
        steps = []
        for i in range(1, 4):
            name = choose.choice(list(FILES))
            value += 1
            steps.append(
                goals.Step(f"Set {name} to {value}", (name,), (i - 1,) if i > 1 else ())
            )
        current = session(root)
        number = goals.create(store, "Soak", steps)
        goals.accept(store, number)
        with patch("continuum_code.models.providers.ask", scripted(root)):
            if choose.random() < 0.5:
                current.command(f"/goal auto {number} 1")
            else:
                for _ in steps:
                    session(root).command(f"/goal next {number}")
        if choose.random() < 0.4:
            session(root).command("/rollback")


def inspect(root):
    """Open the store as the next session would and return any broken promise."""
    from continuum_code.agents import goals

    current = session(root)
    db = current.store.db
    problems = []
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        problems.append("database damaged")
    for state in ("writing", "conflict"):
        if db.execute("SELECT 1 FROM changes WHERE state=?", (state,)).fetchone():
            problems.append(f"{state} change after recovery")
    if db.execute("SELECT 1 FROM applying").fetchone():
        problems.append("unacknowledged write")
    latest = {}
    for row in current.store.active():
        latest.setdefault(row["name"], row["new"])
    for name, label in FILES.items():
        text = (root / name).read_text()
        if not re.fullmatch(label + r" = \d+\n?", text):
            problems.append(f"{name} incomplete")
        if text != latest.get(name, f"{label} = 1\n"):
            problems.append(f"{name} differs from its journal")
    if {p.name for p in root.iterdir()} - {*FILES, "test_values.py"}:
        problems.append("leftover files")
    for row in db.execute("SELECT id FROM goals").fetchall()[-3:]:
        goals.show(current.store, row["id"])
    counts = [
        db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        for t in ("goals", "tasks", "changes")
    ]
    db.close()
    return problems, counts


def soak(seconds, seed, rounds=None, report=print):
    choose = random.Random(seed)
    source = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        root = base / "project"
        root.mkdir()
        for name, label in FILES.items():
            (root / name).write_text(f"{label} = 1\n")
        (root / "test_values.py").write_text(CHECK)
        home = {"CONTINUUM_HOME": str(base / "data"), "HOME": str(base)}
        env = {**os.environ, **home, "CONTINUUM_SIMPLE": "1", "NO_COLOR": "1"}
        deadline = time.monotonic() + seconds
        kills = finished = 0
        counts = [0, 0, 0]
        with patch.dict(os.environ, home):
            while time.monotonic() < deadline and kills != rounds:
                command = [sys.executable, "-B", "-m", "tools.soak", "--worker"]
                process = subprocess.Popen(
                    [*command, str(root), "--seed", str(choose.randrange(1, 10**6))],
                    cwd=source,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
                try:
                    process.stdout.readline()
                    os.set_blocking(process.stdout.fileno(), False)
                    stop = time.monotonic() + choose.uniform(0, 2.5)
                    log = b""
                    while time.monotonic() < stop and process.poll() is None:
                        log = (log + (process.stdout.read() or b""))[-4000:]
                        time.sleep(0.005)
                    if process.poll() is not None:
                        raise SystemExit(
                            f"Worker failed after {kills} kills · seed {seed}\n"
                            + (log + (process.stdout.read() or b"")).decode()
                        )
                    process.send_signal(signal.SIGKILL)
                finally:
                    process.kill()
                    process.wait()
                    process.stdout.close()
                kills += 1
                with redirect_stdout(io.StringIO()):
                    problems, counts = inspect(root)
                if problems:
                    raise SystemExit(
                        f"FAILED after {kills} kills · seed {seed} · "
                        + ", ".join(problems)
                    )
                if kills % 50 == 0:
                    report(f"{kills} kills · goals, tasks, changes {counts}")
            finished = counts[2]
        report(f"OK · {kills} kills · goals, tasks, changes {counts} · seed {seed}")
        return kills, finished


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=float, default=10)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        with patch("continuum_code.core.app.yes", return_value=True):
            work(args.worker, args.seed)
        return
    soak(args.minutes * 60, args.seed, report=lambda text: print(text, flush=True))


if __name__ == "__main__":
    main()
