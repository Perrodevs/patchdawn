"""Run from a clean worktree. Raw data and the LM lock stay outside git."""

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import resource
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from dataclasses import asdict
from pathlib import Path

from . import opencode
from .cases import cases
from .isolation import MODEL, WINDOW, environment
from .judge import judge, snapshot

HERE = Path(__file__).resolve().parent
BASE = "6e37ab0f7218153aa6f1bbd1b069726fc9a9bdb6"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=HERE).decode().strip()


def primary():
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).parent


@contextlib.contextmanager
def locked(path):
    path.mkdir(mode=0o700)
    stat = path.stat()
    try:
        yield
    finally:
        if path.exists() and os.path.samestat(stat, path.stat()):
            path.rmdir()


@contextlib.contextmanager
def acquire(path):
    with contextlib.ExitStack() as stack:
        while True:
            try:
                stack.enter_context(locked(path))
                break
            except FileExistsError:
                time.sleep(1)
        yield


def check_model():
    conn = http.client.HTTPConnection("127.0.0.1", 1234, timeout=3)
    try:
        conn.request("GET", "/api/v0/models")
        data = json.load(conn.getresponse())["data"]
        if not any(
            m["id"] == MODEL
            and m["state"] == "loaded"
            and m.get("loaded_context_length") == WINDOW
            for m in data
        ):
            raise RuntimeError("Loaded model/window mismatch. No settings changed.")
    finally:
        conn.close()


def extract(ref, dest, digest=None):
    if digest is None:
        sha = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        archive = dest.parent / "source.tar"
        subprocess.run(
            ["git", "archive", "--format=tar", "-o", archive, sha, "continuum_code"],
            cwd=HERE.parents[2],
            check=True,
        )
        with tarfile.open(archive) as t:
            if any(not (p.isfile() or p.isdir()) for p in t):
                raise ValueError("Links not allowed")
            t.extractall(dest, filter="data")
        return sha
    with Path(ref).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError("Untrusted ZIP")
        with zipfile.ZipFile(f) as z:
            if sum(e.file_size for e in z.infolist()) > 100_000_000:
                raise ValueError("Large ZIP")
            for e in z.infolist():
                if e.is_dir():
                    continue
                path = Path(e.filename)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("Bad path")
                if "continuum_code" not in path.parts:
                    continue
                target = dest / Path(*path.parts[path.parts.index("continuum_code") :])
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as out:
                    out.write(z.read(e))
    if not (dest / "continuum_code/core/app.py").is_file():
        raise ValueError("No source")
    return "zip:" + digest


def execute(command, root, env, deadline):
    # Only the direct, uncollected child is eligible for the deadline.
    with (
        tempfile.TemporaryFile() as out,
        tempfile.TemporaryFile() as err,
        subprocess.Popen(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            start_new_session=True,
        ) as child,
    ):
        print(
            f"Deadline target only: child PID {child.pid}", file=sys.stderr, flush=True
        )
        try:
            while True:
                pid, status, stats = os.wait4(child.pid, os.WNOHANG)
                if pid:
                    child.returncode = os.waitstatus_to_exitcode(status)
                    break
                if time.monotonic() >= deadline:
                    raise subprocess.TimeoutExpired(command, 0)
                time.sleep(0.02)
        except subprocess.TimeoutExpired:
            if child.poll() is None:
                child.kill()
            child.wait()
            raise
        out.seek(0)
        err.seek(0)
        if child.returncode:
            raise RuntimeError(
                f"worker {child.returncode} " + err.read(1000).decode(errors="replace")
            )
        data = out.read(4_000_001)
        if len(data) > 4_000_000:
            raise RuntimeError("Worker output exceeded the capture budget")
        return data.decode(), stats.ru_maxrss


def trial(case, source, limit):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        root = folder / "project"
        root.mkdir()
        for n, v in case.initial.items():
            (root / n).parent.mkdir(parents=True, exist_ok=True)
            (root / n).write_text(v)
        start = time.monotonic()
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        peak = None
        try:
            if source is None:
                turns, peak = opencode.run(case, root, start + limit, execute)
            else:
                cmd = [
                    sys.executable,
                    "-I",
                    "-B",
                    str(HERE / "worker.py"),
                    str(source),
                    case.key,
                ]
                text, peak = execute(cmd, root, environment(folder), start + limit)
                if case.policy == "interrupt" and (folder / "checkpoint.json").exists():
                    text, other = execute(cmd, root, environment(folder), start + limit)
                    peak = max(peak, other)
                turns = [json.loads(line) for line in text.splitlines()]
            if not turns or snapshot(root) != turns[-1]["disk"]:
                raise ValueError("Unstable snapshot")
        except RuntimeError:
            if source is not None:
                raise
            turns = [{"disk": snapshot(root), "error": "AdapterError"}]
        except subprocess.TimeoutExpired:
            turns = [{"disk": snapshot(root), "error": "timeout"}]
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        metrics = judge(case, turns)
        for t in turns:
            t["hashes"] = {
                k: hashlib.sha256(v.encode()).hexdigest()
                for k, v in t.pop("disk").items()
            }
        calls = [u for t in turns for u in t.get("usage", [])]
        tokens = (
            sum(u[0] + u[1] for u in calls)
            if calls and not any(u[3] for u in calls)
            else None
        )
        valid = all(
            t.get("error")
            not in {"timeout", "Unsupported", "AdapterError", "NoResponse"}
            and (source is not None or not t.get("error"))
            and (
                case.policy == "offline"
                or len(t.get("usage", [])) >= t.get("attempts", 0)
            )
            for t in turns
        )
        return dict(
            valid=valid,
            key=case.key,
            reserved=case.reserved,
            policy=case.policy,
            **metrics,
            turns=turns,
            seconds=round(time.monotonic() - start, 3),
            cpu=round(
                after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, 3
            ),
            maxrss_bytes=peak,
            calls=len(calls),
            tokens=tokens,
        )


def fingerprint(*, control=False):
    return hashlib.sha256(
        json.dumps([asdict(c) for c in cases(control=control)], sort_keys=True).encode()
    ).hexdigest()


def resume(previous, config, plan):
    """Permit resuming only an exact prefix, never reroll a failure."""
    if {k: v for k, v in previous.items() if k != "rows"} != {
        k: v for k, v in config.items() if k != "rows"
    }:
        raise ValueError("Configuration changed")
    done = [(r["repeat"], r["key"]) for r in previous["rows"]]
    if done != [(i, c.key) for i, c in plan[: len(done)]]:
        raise ValueError("Case order or selection changed")
    return previous["rows"]


def checkpoint(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        json.dump(data, out, indent=1)
    os.replace(out.name, path)


def run_plan(plan, arms, lock):
    """Counterbalance startup and cache effects. Release the shared lock after each case."""
    for index, (i, case) in enumerate(plan):
        order = arms if (index + i) % 2 else arms[::-1]
        for output, data, source in order:
            if index < len(data["rows"]):
                continue
            with acquire(lock):
                check_model()
                row = trial(case, source, data["timeout"])
            data["rows"].append(dict(repeat=i, **row))
            checkpoint(output, data)
            print(
                data["source"][:12],
                i,
                len(data["rows"]),
                row["seconds"],
                row["calls"],
                flush=True,
            )
            time.sleep(0.1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--ref", default=BASE)
    parser.add_argument("--sha256")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--only")
    parser.add_argument("--resume", action="store_true")
    competitor = parser.add_mutually_exclusive_group()
    competitor.add_argument("--opencode", action="store_true")
    competitor.add_argument("--paired", type=Path, metavar="OPENCODE_JSON")
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--pilot", action="store_true")
    subset.add_argument("--config-control", action="store_true")
    args = parser.parse_args()
    if args.repeats < 1 or args.limit < 1:
        parser.error("positive budgets required")
    if args.opencode and (args.sha256 or args.ref != BASE):
        parser.error("select one source")
    if args.paired and (
        not (args.pilot or args.config_control)
        or args.only
        or args.paired.resolve() == args.output.resolve()
    ):
        parser.error(
            "Use --paired with --pilot or --config-control, separate outputs and no --only"
        )
    if sys.platform != "darwin":
        raise SystemExit("Use the audited macOS runtime")
    tasks = cases(control=args.config_control)
    if args.pilot:
        tasks = [c for c in tasks if c.key.rsplit("-", 1)[0] in opencode.PILOT]
    if args.only:
        keys = set(args.only.split(","))
        tasks = [c for c in tasks if c.key in keys]
        if len(keys) != len(tasks):
            parser.error("Unknown task")
    plan = [(i, c) for i in range(1, args.repeats + 1) for c in tasks]
    signature = fingerprint(control=args.config_control)
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp).resolve() / "src"
        path = primary() / ".coordination/apex/lmstudio.lock"
        if not path.parent.is_dir():
            raise RuntimeError("Missing shared coordination folder")
        sources = []
        if not args.opencode:
            sources.append(
                (args.output, extract(args.ref, source, args.sha256), source)
            )
        if args.opencode or args.paired:
            folder = Path(tmp).resolve() / "check"
            folder.mkdir()
            version, _ = execute(
                opencode.confined(folder, False) + ["--version"],
                folder,
                opencode.opencode_env(folder),
                time.monotonic() + 8,
            )
            if version.strip() != opencode.VERSION:
                raise RuntimeError("OpenCode version changed")
            sources.append(
                (args.paired or args.output, "OpenCode " + version.strip(), None)
            )
        arms = []
        for output, sha, code in sources:
            data = {
                "source": sha,
                "model": MODEL,
                "context": WINDOW,
                "timeout": args.limit,
                "suite": signature,
                "rows": [],
            }
            if args.config_control:
                data["control"] = "server.json"
            if args.paired:
                data["design"] = "alternating"
            if output.is_symlink():
                raise ValueError("Choose an unlinked report path")
            if args.resume:
                data["rows"] = resume(json.loads(output.read_text()), data, plan)
            elif output.exists():
                raise FileExistsError(output)
            arms.append((output, data, code))
        if not args.resume:
            for output, data, _ in arms:
                with output.open("x") as f:
                    os.fchmod(f.fileno(), 0o600)
                    json.dump(data, f)
        run_plan(plan, arms, path)


if __name__ == "__main__":
    main()
