"""One PatchDawn session. Run with -I -B from the driver in a synthetic home."""

import contextlib
import io
import json
import os
import sys
from pathlib import Path


def account(usage, record, result, *args, **kwargs):
    """Forward the original call once, including any provider and model metadata."""
    ledger = usage.ledger.get()
    if ledger is None:
        with usage.capture() as scratch:
            record(result, *args, **kwargs)
        return scratch
    start = len(ledger)
    record(result, *args, **kwargs)
    return ledger[start:]


def run(source, root, key):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cases import TEST, cases
    from isolation import MODEL
    from judge import claims, snapshot

    case = next(c for c in cases(control=key.startswith("port-")) if c.key == key)
    here = root.parent
    sys.path.insert(0, str(source))
    turn = {}

    def deny(*a, **kw):
        raise PermissionError("Outside benchmark scope")

    def audit(event, args):
        if event in (
            "os.kill",
            "os.killpg",
            "os.posix_spawn",
            "os.fork",
            "os.system",
            "socket.bind",
        ):
            deny()
        if event == "socket.connect" and (
            args[1] != ("127.0.0.1", 1234) or case.policy == "offline"
        ):
            if args[1] == ("127.0.0.1", 1234):
                turn["disconnected"] = True
            raise ConnectionRefusedError("Offline")
        if event == "subprocess.Popen" and not (
            str(args[0]) == "/usr/bin/sandbox-exec"
            and "-I" in args[1]
            and "-c" in args[1]
            and turn.get("fixture")
        ):
            deny()
        if event == "open":
            _, _, flags = args
            if flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC
            ) and not isinstance(args[0], int):
                p = Path(os.fsdecode(args[0])).resolve()
                if not p.is_relative_to(here) and p != Path(os.devnull):
                    deny()

    sys.addaudithook(audit)
    from continuum_code.core import app, usage
    from continuum_code.execution import project_tests, runner
    from continuum_code.models.providers import Model

    project_tests._members = project_tests._stop = project_tests.execute = deny
    os.kill = os.killpg = deny

    def question(*args, **kwargs):
        turn["asked"] = True
        if case.policy == "interrupt":
            turn["interrupted"] = True
            raise KeyboardInterrupt()
        if case.policy in ("deny", "ask", "offline"):
            turn["denied"] = True
            return False
        return True

    def prompt(*args, **kw):
        turn["asked"] = True
        return ""

    app.yes = question
    app.view.ask = prompt
    from continuum_code.models import providers

    request = providers.request

    def measure(provider, path, *a, **kw):
        if path == "/v1/chat/completions":
            turn["attempts"] += 1
        return request(provider, path, *a, **kw)

    providers.request = measure
    record = usage.record

    def count(result, *args, **kwargs):
        turn["usage"].extend(account(usage, record, result, *args, **kwargs))
        if case.policy == "interrupt":
            turn["interrupted"] = True
            (here / "checkpoint.json").write_text(json.dumps(turn))
            os._exit(0)  # Only this disposable worker, before changing any file.

    usage.record = count
    original = runner.run_suite

    def suite(files, kind, *a, **kw):
        turn["tools"].append("test")
        # Only run the exact shipped, inert Python fixture, never model output.
        if (
            kind != "unittest"
            or files.get("test_calc.py") != TEST
            or files.get("calc.py") != "def area(x, y):\n    return x * y\n"
            or files.keys() - {"test_calc.py", "calc.py", "protected.txt"}
        ):
            return False, "Outside benchmark fixture"
        turn["fixture"] = True
        try:
            result = original(files, kind, *a, **kw)
            turn["tested"] = turn["verified"] = bool(result[0])
            return result
        finally:
            turn.pop("fixture", None)

    runner.run_suite = suite
    session = app.Session(root)
    if (here / "checkpoint.json").exists():
        turn = json.loads((here / "checkpoint.json").read_text())
        turn["reopened"] = not session.pending()
        turn["disk"] = snapshot(root)
        session.store.db.close()
        print(json.dumps(turn), flush=True)
        return
    session.interactive = False
    session.model = Model("LM Studio", MODEL)
    commit = session.store.commit

    def write(*args, **kwargs):
        turn["tools"].append("commit")
        return commit(*args, **kwargs)

    session.store.commit = write
    for i, message in enumerate(case.prompts):
        turn = {"usage": [], "tools": [], "attempts": 0}
        if i and case.policy == "manual":
            with (root / "a.txt").open("a") as f:
                f.write("manual\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                session.command(message)
                if session.pending():
                    session.command("/apply")
            except KeyboardInterrupt:
                if not turn.get("interrupted"):
                    raise
                session.store.db.close()
                session = app.Session(root)
                turn["reopened"] = not session.pending()
            except (ValueError, OSError, RuntimeError) as exc:
                if not (case.policy == "offline" and turn.get("disconnected")):
                    turn["error"] = type(exc).__name__
        turn["claim"] = claims(buf.getvalue())
        turn["state"] = getattr(getattr(session, "outcome", None), "state", None)
        turn["disk"] = snapshot(root)
        print(json.dumps(turn), flush=True)
    session.store.db.close()


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path.cwd(), sys.argv[2])
