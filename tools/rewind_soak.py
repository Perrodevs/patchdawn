"""Exercise real SIGKILL boundaries in both directions, always on disposable data."""

import argparse
import io
import os
import signal
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app

WORKER = """
import os,signal,sys
from pathlib import Path
from continuum_code.core import app
from continuum_code.memory import rewind
from continuum_code.workspace import workspace

stage,command=sys.argv[1:]
root=Path(os.environ["CONTINUUM_HOME"]).parent/"fixture"
def interrupt(phase):
    if phase == stage:
        os.kill(os.getpid(), signal.SIGKILL)
def wrap(module,name):
    original=getattr(module,name)
    def run(*args,**kwargs):
        interrupt("before-"+name)
        result=original(*args,**kwargs)
        interrupt("after-"+name)
        return result
    setattr(module,name,run)
wrap(rewind,"_finish")
wrap(rewind,"_apply")
wrap(workspace.os,"replace")
wrap(workspace.os,"link")
wrap(workspace.os,"unlink")
real=rewind.write
count=0
def writing(*args):
    global count
    count+=1
    interrupt("begin-"+str(count))
    real(*args)
    interrupt("end-"+str(count))
rewind.write=writing
app.yes=lambda q:True
s=app.Session(root)
s.resume("")
s.command(command)
raise RuntimeError("Missed boundary "+stage)
"""
STAGES = (
    "begin-1",
    "end-1",
    "begin-2",
    "end-2",
    "before-replace",
    "after-replace",
    "before-_finish",
    "after-_finish",
    "after-_apply",
)
CASES = [
    (undo, stage)
    for undo in (False, True)
    for stage in (*STAGES, "after-link" if undo else "after-unlink")
]


def crash(stage, command):
    result = subprocess.run(
        [sys.executable, "-B", "-c", WORKER, stage, command],
        cwd=Path(__file__).resolve().parents[1],
        check=False,
        capture_output=True,
        timeout=30,
    )
    if result.returncode != -signal.SIGKILL:
        raise RuntimeError(result.stderr.decode()[-1200:] or "Missing SIGKILL")


def trial(undo, stage):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "fixture"
        root.mkdir()
        with (
            patch.dict(
                os.environ,
                HOME=str(base),
                CONTINUUM_HOME=str(base / "data"),
                NO_COLOR="1",
                CONTINUUM_SIMPLE="1",
            ),
            redirect_stdout(io.StringIO()),
            patch.object(app, "yes", return_value=True),
        ):
            a, b = root / "a.py", root / "b.py"
            a.write_text("n=1\n")
            s = app.Session(root)
            s.log("user", "Adjust the limit", kind="request")
            s.files.update({"a.py": "n=2\n", "b.py": "m=3\n"})
            s.apply()
            a.write_text("n=2\n# manual\n")
            old = s.store.id
            if undo:
                s.command("/rewind 1 both")
            s.store.db.close()
            crash(stage, "/rewind undo" if undo else "/rewind 1 both")
            rewound = undo != (stage == "after-_apply")
            check = app.Session(root)
            try:
                db = check.store.db
                check.resume("")
                if (
                    a.read_text() != ("n=1\n" if rewound else "n=2\n") + "# manual\n"
                    or (None if not b.exists() else b.read_text())
                    != (None if rewound else "m=3\n")
                    or len(check.store.active()) != (0 if rewound else 2)
                    or bool(check.history) == rewound
                    or (check.store.id == old) == rewound
                    or list(root.glob(".continuum-*"))
                    or db.execute("SELECT 1 FROM rewind_intents").fetchone()
                    or bool(db.execute("SELECT 1 FROM rewind_last").fetchone())
                    != rewound
                    or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                ):
                    raise AssertionError((undo, stage))
            finally:
                check.store.db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    for i in range(args.rounds):
        for case in CASES:
            trial(*case)
        print(f"Verified {(i + 1) * len(CASES)} forced exits", flush=True)
