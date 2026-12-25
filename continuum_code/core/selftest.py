"""Try the functions of the program in a disposable copy with invented data.

It runs as a separate program with its own home, data folder and project. It
starts in offline mode, so it cannot reach the internet or the person's files.
"""

import io
import json
import os
import signal
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

from continuum_code.execution import owned

CODE = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from continuum_code.core.selftest import main; main()"
)
STEP_SECONDS = 12
NO_GIT = "Git unavailable|Git is not installed"
OLD = "def total(a, b):\n    return a - b\n"
NEW = "def total(a, b):\n    return a + b\n"
TEST = (
    "import unittest\nfrom shop import total\n\n\nclass Shop(unittest.TestCase):\n"
    "    def test_total(self):\n        self.assertEqual(total(2, 3), 5)\n"
)
NOTES = (
    "# Bees\n\nBees make honey from the nectar of flowers. A colony can hold "
    "fifty thousand bees in summer.\n\nThe queen lays the eggs of the colony.\n"
)
# Commands and what they must say. None accepts any answer without a failure.
CHAT = {
    "Chats": (
        ("a question about bees", "Bees make honey"),
        ("/history", "question about bees"),
        ("/history search bees", "bees"),
        ("/rename Bees", "Bees"),
        ("/favorite", "Favorite"),
        ("/fork", "Branch"),
        ("/new", "Chats|chats"),
        ("/chats bees", "Bees"),
        ("/sessions", "Bees"),
        ("/resume 1", "/history|Bees"),
        ("/archive", "Archived"),
        ("/archive", "Back"),
        ("/btw a question about bees", "Bees make honey"),
        ("/copy", None),
        ("/context", "Context used"),
        ("/compact", "short|Context"),
    ),
    "Documents and study": (
        ("/library add {notes}", "notes"),
        ("/library", "notes"),
        ("/library search honey", "honey"),
        ("/library open 1", "Bees"),
        ("/study", "documents"),
        ("/research", "Try"),
    ),
    "What it knows about you": (
        ("/remember I like short answers", "Saved"),
        ("/remember", "short answers"),
        ("/privacy", "Model connections"),
    ),
    "Look and settings": (
        ("/theme Japanese Garden", "Japanese Garden"),
        ("/theme TON 618", "TON 618"),
        ("/ambient off", "False"),
        ("/ambient on", "True"),
        ("/effects off", "False"),
        ("/effects on", "True"),
        ("/settings", None),
        ("/profile", "Companion"),
        ("/help", "Getting started"),
        ("/help find a chat", "/chats"),
        ("/help all", "/theme"),
    ),
}
PROJECT = {
    "Changes to your files": (
        ("/files", "shop.py"),
        ("/read shop.py", "return a - b"),
        ("fix the total", "Proposal"),
        ("/diff", "return a [+] b"),
        ("/apply", "Applied|Saved|Written|✓"),
        ("/backups", "."),
        ("/why shop.py", "shop.py"),
        ("/undo", "return a - b|Restored|Undone"),
        ("/redo", "Redone"),
        ("/undo", "Undone"),
        ("/run shop.py", "It finished"),
        ("/move shop.py till.py", "Moved"),
        ("/undo", "Undone"),
        ("/delete shop.py", "Deleted"),
        ("/undo", "Undone"),
        ("/timeline save Trial", "Saved"),
        ("/timeline", "Trial"),
        ("/restore 1 shop.py", "Restored and checked"),
        ("/timeline compare Trial", "shop.py"),
        ("/restore Trial", "Restored and checked"),
        ("/timeline forget Trial", "Removed"),
        ("/proof", "checked on disk"),
        ("/proof check", "as it was saved"),
        ("/rewind", "fix the total"),
        ("fix the total", "Proposal"),
        ("/export diff", "return a"),
        ("/discard", None),
        ("/diff", "No pending"),
        ("/pick", "No pending"),
    ),
    "Tests and code": (
        ("/test", "test_total"),
        ("/check", None),
        ("/languages", "unittest"),
        ("/map", "2 files"),
        ("/index", "2 files"),
        ("/refs total", "shop.py"),
        ("/deps", "shop"),
        ("/container", None),
        ("/web", None),
    ),
    "Git": (
        ("/git", "shop.py|main|No changes|clean"),
        ("/commit shop.py test_shop.py", "Committed"),
        ("/branch new trial", "trial"),
        ("/branch", "trial"),
    ),
    "Plans and tasks": (
        ("/goal new Check the total", "Check the total"),
        ("/goal", "Check the total"),
        ("/away", None),
        ("/tasks", "fix the total"),
        ("/goal show 1", "Look at the sum"),
        ("/continue", None),
        ("/pause Trial", None),
        ("/replay", "Replay"),
        ("/plan", "Plan mode"),
        ("/workspace list", None),
        ("/permissions ask", "Ask for approval"),
        ("/hints on", "Hints"),
        ("/hints off", "off"),
        ("/batch", None),
        ("/rollback", None),
        ("/cancel", None),
    ),
    "Extra tools": (
        ("/skills", "review"),
        ("/skill", None),
        ("/plugins", "plugins"),
        ("/plugin", None),
        ("/hook", None),
        ("/mcp servers", None),
        ("/mcp list", None),
        ("/rules", None),
        ("/memory", None),
        ("/nodes", None),
        ("/router", None),
        ("/route", None),
        ("/fleet", None),
        ("/monitor", None),
    ),
    "AI helpers": (
        ("/eval", None),
        ("/tune", "Performance"),
        ("/fit", "GB|Hardware not detected"),
        ("/status", "Balanced"),
        ("/resources", None),
        ("/activity", None),
        ("/offline", "refused"),
        ("/agents", None),
        ("/team", None),
        ("/parallel", None),
        ("/review", None),
        ("/explain", None),
    ),
}
# Not tried, with the reason. The first four are checked by the checkup itself.
LEFT_OUT = {
    "/language": "changes your private language preference",
    "/doctor": "this is the doctor",
    "/setup": "checked with your AI",
    "/model": "checked with your AI",
    "/provider": "checked with your AI",
    "/benchmark": "measures your AI for a while",
    "/project": "opens a window",
    "/finder": "opens a window",
    "/exit": "closes the program",
}


class Slow(Exception):
    pass


def root():
    """The archive or folder this program was loaded from."""
    archive = getattr(getattr(__spec__, "loader", None), "archive", None)
    return archive or str(Path(__file__).resolve().parents[2])


def arguments():
    return [sys.executable, "-I", "-B", "-c", CODE, root()]


def environment(folder):
    keep = ("PATH", "LANG", "LC_ALL", "TMPDIR")
    return {k: os.environ[k] for k in keep if k in os.environ} | {
        "HOME": folder,
        "CONTINUUM_HOME": os.path.join(folder, "data"),
        "CONTINUUM_OFFLINE": "1",
        # Internal smoke checks match the original English strings.
        "LC_ALL": "C",
    }


def run():
    """Start the disposable copy and yield (area, tried, failures) as it goes."""
    with tempfile.TemporaryDirectory(prefix="patchdawn-check-") as folder:
        folder = os.path.realpath(folder)
        child = subprocess.Popen(
            arguments(),
            cwd=folder,
            env=environment(folder),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        finished, family = False, owned.Family(child)
        try:
            for line in child.stdout:
                row = json.loads(line)
                if row == "done":
                    finished = True
                    break
                yield tuple(row)
        finally:
            if not finished:
                family.stop()
            detail = child.communicate()[1].strip().splitlines()
        if not finished:
            reason = detail[-1][:200] if detail else "It closed by itself."
            yield "The trial itself", 1, [["start", reason]]


def attempt(session, line, wanted):
    """Run one command. Return what went wrong, or an empty text."""
    import re

    out = io.StringIO()
    signal.alarm(STEP_SECONDS)
    try:
        with redirect_stdout(out):
            session.command(line)
    except Slow:
        return f"No answer after {STEP_SECONDS} seconds."
    except ValueError as exc:
        # A refusal in plain words is an answer, unless something was expected.
        out.write(str(exc))
        if wanted and not re.search(wanted, str(exc), re.IGNORECASE):
            return str(exc)[:200]
    except Exception as exc:  # noqa: BLE001 - any other failure is the finding
        return f"{type(exc).__name__}: {exc}"[:200]
    finally:
        signal.alarm(0)
    if wanted and not re.search(wanted, out.getvalue(), re.IGNORECASE):
        return "It did not show what was expected."
    return ""


def project_areas():
    """Without Git installed, its commands only have to say so."""
    from continuum_code.workspace import git_work

    try:
        git_work.program()
        return PROJECT
    except git_work.GitError:
        pass
    return {**PROJECT, "Git": tuple((line, NO_GIT) for line, _ in PROJECT["Git"])}


def sweep(session, areas, values, send, state):
    for area, steps in areas.items():
        failures = []
        for line, wanted in steps:
            text = line.format(**values)
            state["applying"] = text.startswith("/")
            if problem := attempt(session, text, wanted):
                failures.append([line.partition(" {")[0], problem])
        send([area, len({line for line, _ in steps}), failures])


def prepare(base):
    """Replace what needs a person, a window or an AI. This process is discarded."""
    from continuum_code.core import app, assistant, desktop, profiles
    from continuum_code.models.providers import Model
    from continuum_code.terminal import console_view, settings

    def propose(*args, **options):
        # Only the invented project has this file.
        if session["now"].profile.chat:
            return {"reply": "Bees make honey from nectar.", "read": "", "edits": []}
        return {
            "reply": "The sum was a subtraction.",
            "read": "",
            "edits": [{"file": "shop.py", "before": OLD, "after": NEW}],
        }

    session = {"applying": False}
    # The proposal waits, so the later steps can look at it and apply it.
    app.yes = lambda question: "Apply" not in question or session["applying"]
    app.propose = propose
    assistant.copy_reply = lambda history: None
    desktop.pick = lambda *args: ""
    console_view.ask = lambda text="", **options: (
        "Look at the sum" if text.startswith("Step 1 ") else ""
    )
    settings.simple = lambda menu: "close"
    project = base / "project"
    project.mkdir()
    (project / "shop.py").write_text(OLD)
    (project / "test_shop.py").write_text(TEST)
    # A repository made by hand, because offline mode starts no other program.
    git = project / ".git"
    for name in ("objects", "refs/heads"):
        (git / name).mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n")
    (git / "config").write_text(
        "[core]\n\trepositoryformatversion = 0\n\tbare = false\n"
        "[user]\n\tname = Check\n\temail = check@localhost\n"
    )
    notes = base / "notes.md"
    notes.write_text(NOTES)

    def start(chat):
        profile = profiles.Profile("Companion", "Companion") if chat else None
        session["now"] = app.Session(None if chat else project, profile=profile)
        session["now"].model = Model("LM Studio", "check")
        return session["now"]

    return start, {"notes": str(notes)}, session


def main():
    base = Path(os.environ["HOME"])
    stream = sys.stdout

    def send(row):
        print(json.dumps(row), file=stream, flush=True)

    def late(*args):
        raise Slow

    signal.signal(signal.SIGALRM, late)
    start, values, state = prepare(base)
    sweep(start(True), CHAT, values, send, state)
    sweep(start(False), project_areas(), values, send, state)
    send("done")
