"""Plans that run unattended, with real tests and storage, and a fake model."""

import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import away, goals
from continuum_code.core import app, task_resources
from continuum_code.models import providers

ROOT = Path(__file__).resolve().parents[2]
CHECK = (
    "import unittest\nclass Check(unittest.TestCase):\n def test_all(self):\n"
    "  import one, two\n  self.assertGreater(one.x + two.x, 0)\n"
)


class Away(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "project"
        self.root.mkdir()
        (self.root / "one.py").write_text("x = 1\n")
        (self.root / "two.py").write_text("x = 1\n")
        (self.root / "test_all.py").write_text(CHECK)
        self.original = self.state()
        self.s = self.open()
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.level = self.enterContext(patch.object(away, "battery", return_value=None))
        self.enterContext(patch.object(away.desktop, "MAC", False))
        self.calls = 0
        self.during = None
        self.enterContext(
            patch("continuum_code.models.providers.ask", side_effect=self.reply)
        )

    def open(self):
        session = app.Session(self.root)
        session.model = providers.Model()
        self.addCleanup(session.store.db.close)
        return session

    def state(self):
        return {p.name: p.read_text() for p in self.root.glob("*.py")}

    def reply(self, model, messages, *args, **kwargs):
        task_resources.reserve(1, 200)
        self.calls += 1
        self.assertEqual(self.state(), self.original)
        text = json.dumps(messages)
        name = "one.py" if text.count("Raise one") else "two.py"
        if self.during:
            self.during()
        if "impossible" in text:
            return {"reply": "No idea", "edits": []}
        before = "x = 1\n" if "again" not in text else "x = 5\n"
        return {
            "reply": "Done",
            "edits": [
                {"file": name, "before": before, "after": before.replace("=", "= 1 +")}
            ],
        }

    def plan(self, text, name, *more):
        steps = [goals.Step(text, (name,), ())]
        steps += [goals.Step(t, (name,), (i,)) for i, t in enumerate(more, 1)]
        number = goals.create(self.s.store, text, steps)
        self.run_command(f"/away add {number}")
        return number

    def run_command(self, line, session=None):
        out = io.StringIO()
        with redirect_stdout(out):
            (session or self.s).command(line)
        return out.getvalue()

    def saved(self):
        return {r["goal"]: r["state"] for r in away.rows(self.s.store)}

    def test_two_plans_finish_and_wait_for_approval(self):
        first, second = (
            self.plan("Raise one", "one.py"),
            self.plan("Raise two", "two.py"),
        )
        out = self.run_command("/away start 1")
        self.assertEqual(self.yes.call_count, 1)
        self.assertIn("nothing was applied", out)
        self.assertEqual(self.saved(), {first: "finished", second: "finished"})
        self.assertEqual(self.state(), self.original)
        # A new window sees the same queue and applies it.
        other = self.open()
        self.run_command("/away review", other)
        self.assertEqual(self.yes.call_count, 3)
        self.assertEqual(self.state()["one.py"], "x = 1 + 1\n")
        self.assertEqual(self.state()["two.py"], "x = 1 + 1\n")
        self.assertEqual(goals._find(self.s.store, second)["state"], "done")
        self.assertEqual(self.saved(), {})
        self.run_command("/undo two.py", other)
        self.assertEqual(self.state()["two.py"], "x = 1\n")

    def test_one_failure_does_not_stop_the_others(self):
        bad, good = self.plan("impossible", "one.py"), self.plan("Raise two", "two.py")
        out = self.run_command("/away start 1")
        self.assertEqual(self.saved(), {bad: "stopped", good: "finished"})
        self.assertIn("needs you", out)
        self.assertIn("proposed no changes", out)
        self.run_command("/away review")
        self.assertEqual(self.state()["one.py"], "x = 1\n")
        self.assertEqual(self.state()["two.py"], "x = 1 + 1\n")

    def test_declining_writes_nothing_and_later_plans_run_again(self):
        first, second = (
            self.plan("Raise one", "one.py"),
            self.plan("Raise two", "two.py"),
        )
        self.run_command("/away start 1")
        self.yes.return_value = False
        self.run_command("/away review")
        self.assertEqual(self.state(), self.original)
        self.assertEqual(self.saved(), {first: "finished", second: "finished"})
        self.yes.return_value = True
        self.run_command(f"/away remove {first}")
        out = self.run_command("/away review")
        self.assertIn("has to run again", out)
        self.assertEqual(self.state(), self.original)
        self.run_command("/away start 1")
        self.run_command("/away review")
        self.assertEqual(self.state()["two.py"], "x = 1 + 1\n")

    def test_limits_pause_the_queue(self):
        first, second = (
            self.plan("Raise one", "one.py"),
            self.plan("Raise two", "two.py"),
        )
        out = self.run_command("/away start 1 calls=1")
        self.assertIn("calls were used", out)
        self.assertEqual(self.saved(), {first: "finished", second: "running"})
        self.level.return_value = 20
        out = self.run_command("/away start 1 battery=25")
        self.assertIn("Battery at 20%", out)
        self.assertEqual(self.calls, 1)
        self.level.return_value = None
        self.run_command("/away start")
        self.assertEqual(self.saved(), {first: "finished", second: "finished"})
        self.assertEqual(self.state(), self.original)

    def test_the_time_limit(self):
        self.plan("Raise one", "one.py")
        clock = time.monotonic
        self.during = lambda: setattr(self, "late", 4000)
        self.late = 0
        with patch.object(away.time, "monotonic", lambda: clock() + self.late):
            out = self.run_command("/away start 1")
        self.assertIn("time ended", out)
        self.assertEqual(self.state(), self.original)

    def test_a_changed_project_or_plan_is_never_applied(self):
        number = self.plan("Raise one", "one.py")
        self.run_command("/away start 1")
        (self.root / "two.py").write_text("x = 7\n")
        out = self.run_command("/away review")
        self.assertIn("has to run again", out)
        self.assertEqual(self.state()["one.py"], "x = 1\n")
        self.assertEqual(self.saved(), {number: "queued"})

    def test_shutdown_keeps_finished_steps(self):
        """Kill the whole process in the second step, as a power cut would."""
        self.plan("Raise one", "one.py", "Raise one again")
        code = f"""
import os, signal
from unittest.mock import patch
from continuum_code.agents import away
from continuum_code.core import app
from continuum_code.models import providers
calls = []
def ask(model, messages, *args, **kwargs):
    calls.append(1)
    if len(calls) == 2:
        os.kill(os.getpid(), signal.SIGKILL)
    return {{"reply": "Done", "edits": [
        {{"file": "one.py", "before": "x = 1\\n", "after": "x = 5\\n"}}]}}
session = app.Session({str(self.root)!r})
session.model = providers.Model()
with patch("continuum_code.models.providers.ask", side_effect=ask), \\
     patch("continuum_code.core.app.yes", return_value=True):
    session.command("/away start 1")
"""
        code = code.replace("Session('", "Session(__import__('pathlib').Path('", 1)
        code = code.replace("')\nsession.model", "'))\nsession.model", 1)
        result = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, check=False
        )
        self.assertEqual(result.returncode, -9, result.stderr.decode())
        self.assertEqual(self.state(), self.original)
        session = self.open()
        self.assertIn("interrupted", self.run_command("/away", session))
        self.run_command("/away start 1", session)
        self.assertEqual(self.calls, 1)
        self.run_command("/away review", session)
        self.assertEqual(self.state()["one.py"], "x = 1 + 5\n")

    def test_refused(self):
        for text in ("start", "start 99", "start x=1", "add 9", "remove 1", "what"):
            with self.subTest(text), self.assertRaises(ValueError):
                self.run_command("/away " + text)
        number = goals.create(self.s.store, "No files", [goals.Step("Do it", (), ())])
        with self.assertRaisesRegex(ValueError, "needs its files"):
            self.run_command(f"/away add {number}")


if __name__ == "__main__":
    unittest.main()
