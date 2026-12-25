"""Run one file of the project in a disposable copy and show what it says."""

import difflib
import os
import stat
import sys
import time
from pathlib import Path

from continuum_code.core import witness
from continuum_code.execution.runner import node_executable, restricted
from continuum_code.security import sandbox
from continuum_code.terminal import console_view
from continuum_code.terminal.language import said, t
from continuum_code.workspace.workspace import clean, ends, redact

SECONDS = 20
# Isolated mode leaves out the folder of the script, which its imports need.
_PYTHON = """
import os, runpy, sys, traceback
name = sys.argv[1]
sys.argv = [name]
sys.path[:0] = [os.path.dirname(os.path.abspath(name)), os.getcwd()]
try:
    runpy.run_path(name, run_name="__main__")
except Exception as error:
    # Start at the person's own file and leave out the lines of this launcher.
    trace = error.__traceback__
    while trace and trace.tb_frame.f_code.co_filename != name:
        trace = trace.tb_next
    sys.stdout.flush()
    traceback.print_exception(type(error), error, trace)
    sys.exit(1)
"""
RUNS = {".py": "python", ".js": "node", ".mjs": "node", ".cjs": "node"}


def _command(name, project):
    kind = RUNS.get(Path(name).suffix.lower())
    if kind == "python":
        exe = os.path.realpath(sys.executable)
        return exe, [exe, "-I", "-B", "-u", "-X", "utf8", "-c", _PYTHON, name]
    if kind == "node":
        node = node_executable(project)
        if not node:
            raise ValueError("Node is not installed. It is needed to run JavaScript.")
        exe = os.path.realpath(node)
        return exe, [exe, "./" + name]
    raise ValueError(
        f"PatchDawn can run Python and JavaScript files, not {clean(Path(name).name)}. "
        + (
            "Use /web to check a page."
            if name.lower().endswith(".html")
            else "Use /test for the tests of other languages."
        )
    )


def _choose(session, name):
    if not name:
        found = [n for n in session.files if Path(n).suffix.lower() in RUNS]
        raise ValueError(
            "Which file? Try /run " + (clean(found[0]) if found else "main.py")
        )
    name = name.strip("\"'").removeprefix("./")
    if name in session.files:
        return name
    same = [n for n in session.files if n.rpartition("/")[2] == name]
    if len(same) == 1:
        return same[0]
    near = same or difflib.get_close_matches(name, session.files, 3)
    raise ValueError(
        f"There is no {clean(name)} in this project."
        + (" Did you mean " + clean(", ".join(near[:3])) + "?" if near else "")
    )


def _written(root, files, found):
    """Names the program wrote in the copy. Links are never followed."""
    for folder, folders, names in os.walk(root):
        folders[:] = [f for f in folders if f != "__pycache__"]
        for name in names:
            path = Path(folder) / name
            relative = path.relative_to(root).as_posix()
            if len(found) >= 20:
                return
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue  # Reading a pipe would never end.
                same = info.st_size <= 400_000 and files.get(relative) == (
                    path.read_text()
                )
            except (OSError, UnicodeError):
                same = False
            if not same:
                found.append(relative)


def run(session, name, yes):
    """Return the exit status, or None when nothing ran."""
    session.refresh()
    name = _choose(session, name)
    exe, args = _command(name, session.root)
    if found := sandbox.problem():
        raise ValueError(f"Nothing ran. {found}")
    if session.masked_files:
        session.report_masks()
    if not yes(
        t(
            "Run {name} in a separate copy, without internet, for up to {seconds} seconds?",
            name=clean(name),
            seconds=SECONDS,
        )
    ):
        print(t("  Nothing ran."))
        return None
    wrote = []
    start = time.monotonic()
    code, output, stopped = restricted(
        dict(session.files),
        args,
        exe,
        "Running " + clean(name),
        writable=True,
        seconds=SECONDS,
        after=lambda root: _written(root, session.files, wrote),
    )
    text = redact(clean(output.decode(errors="replace"))).rstrip()
    shown = ends(text, 6000)
    if shown:
        console_view.details(shown.splitlines())
    else:
        print(t("  It printed nothing."))
    spent = f"{time.monotonic() - start:.1f} s"
    if stopped:
        state = f"{stopped} It may be waiting, or repeating forever."
    elif code:
        state = f"It failed · exit status {code} · {spent}"
    else:
        state = f"It finished · exit status 0 · {spent}"
    print("  " + ("×" if stopped or code else "✓"), clean(name), "·", said(state))
    witness.note(
        "runs", what="run " + name, passed=not stopped and code == 0, detail=state
    )
    if "EOFError" in text or "EOF when reading" in text:
        print(t("  It asks for typed answers, and here nobody can type them."))
        print(
            t("  Run it yourself in another window · python3 {name}", name=clean(name))
        )
    if "Operation not permitted" in text and code:
        print(t("  The copy has no internet and lets no program start another one."))
    if wrote:
        print(
            t("  It wrote"),
            clean(", ".join(wrote[:6])),
            t("in the copy. Your project did not change."),
        )
    session.log(
        "assistant",
        f"Ran {name} in a copy · {state}\nOutput (data)\n{ends(text, 1500)}",
        kind="run",
    )
    session.save()
    return None if stopped else code
