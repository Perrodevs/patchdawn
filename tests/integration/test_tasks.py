"""Crash real child processes on disposable files, with deterministic model responses."""

import io
import os
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import tasks
from continuum_code.core.app import Session
from continuum_code.memory import storage
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.models.providers import Model


def proposal(*files):
    return {
        "reply": "edit",
        "edits": [{"file": name, "before": "x=1", "after": "x=2"} for name in files],
    }


CRASH = """
import os, sys, signal
from pathlib import Path
from unittest.mock import patch
from tests.integration.test_tasks import proposal, Session
s = Session(Path(sys.argv[1]))
def stop(*args, **kwargs):
    os.kill(os.getpid(),signal.SIGKILL)
phase=sys.argv[2]
if phase=='generate':
    with patch('continuum_code.core.app.propose',stop):
        s.command("first task")
else:
    s.store.finish=stop
    with patch('builtins.input',return_value='y'),patch('continuum_code.core.app.propose',return_value=proposal(*sys.argv[3:])):
        s.command("edit files")
"""


class TaskTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(folder / "state")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.answer = self.enterContext(patch("builtins.input", return_value="n"))
        self.root = folder / "project"
        self.root.mkdir()
        self.a, self.b = self.root / "a.py", self.root / "b.py"
        for path in (self.a, self.b):
            path.write_text("x=1")
        self.s = self.session()

    def session(self, root=None):
        session = Session(root or self.root)
        self.addCleanup(session.store.db.close)
        return session

    def crash(self, *params):
        result = subprocess.run(
            [sys.executable, "-B", "-c", CRASH, str(self.root), *params],
            cwd=Path(__file__).resolve().parents[2],
            timeout=12,
            check=False,
        )
        self.assertEqual(result.returncode, -signal.SIGKILL)
        self.s = self.session()

    def state(self, n=1):
        return tasks.status(tasks.find(self.s.store, n))

    def stage(self, *paths):
        with patch("continuum_code.core.app.propose", return_value=proposal(*paths)):
            self.s.command("change selected files")

    def test_kill_before_first_chat(self):
        self.crash("generate")
        self.assertEqual(self.state(), "interrupted")
        self.s.command("/tasks")
        self.assertIn("first task", self.out.getvalue())
        with patch(
            "continuum_code.core.app.propose", return_value={"reply": "hello"}
        ) as ask:
            self.s.command("/continue")
            self.assertEqual(ask.call_args.args[3], "first task")
            with self.assertRaises(ValueError):
                self.s.command("/continue 1")
            ask.assert_called_once()
        self.assertEqual(self.state(), "completed")

    def test_continue_unsaved_task_from_another_chat_keeps_reply_visible(self):
        self.crash("generate")
        self.s.log("user", "other session")
        self.s.save()
        original = self.s.store.id
        self.s.interactive = True
        with (
            patch("continuum_code.core.app.view.welcome") as draw,
            patch(
                "continuum_code.core.app.propose", return_value={"reply": "restored"}
            ),
        ):
            self.s.command("/continue 1")
            self.assertFalse(draw.call_args.kwargs["hints"])
            self.assertFalse(self.s.hints)
            self.assertEqual(self.s.history[-1]["content"], "restored")
            self.assertNotEqual(original, self.s.store.id)
            self.s.start_fresh(choose=False)
            self.assertTrue(draw.call_args.kwargs["hints"])
        self.assertEqual(self.state(), "completed")

    def test_kill_after_first_replacement(self):
        self.crash("write", "a.py", "b.py")
        self.assertEqual(self.a.read_text(), "x=2")
        self.assertEqual(self.b.read_text(), "x=1")
        self.answer.return_value = "y"
        with (
            patch("continuum_code.memory.storage.write", wraps=storage.write) as writer,
            patch("continuum_code.core.app.propose", side_effect=AssertionError),
        ):
            self.s.command("/continue 1")
            self.assertEqual([call.args[1] for call in writer.call_args_list], ["b.py"])
        self.assertEqual(self.state(), "completed")
        self.s.command("/rollback 1")
        self.assertEqual(self.state(), "reverted")
        self.assertEqual([p.read_text() for p in (self.a, self.b)], ["x=1", "x=1"])

    def test_kill_after_last_write(self):
        self.crash("write", "a.py")
        self.assertEqual(self.state(), "completed")
        with (
            patch("continuum_code.memory.storage.write", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            self.s.command("/continue 1")
        self.assertEqual(self.a.read_text(), "x=2")

    def test_local_connection_refused_then_recovered(self):
        # A bound, non-listening port induces ECONNREFUSED without stopping LM Studio.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            with (
                patch.dict(providers.LOCAL, {"LM Studio": sock.getsockname()[1]}),
                self.assertRaisesRegex(ValueError, "connect to LM Studio"),
            ):
                self.s.command("say hello")
        self.assertEqual(self.state(), "paused")
        with patch(
            "continuum_code.core.app.propose", return_value={"reply": "hello"}
        ) as ask:
            self.session().command("/continue")
            ask.assert_called_once()
        self.assertEqual(self.state(), "completed")

    def test_staged_plugin_rollback(self):
        self.s.stage_plugin("demo", "replace", "a.py", "x=1", "x=2")
        self.assertEqual(self.state(), "pending")
        self.answer.return_value = "y"
        self.s.command("/continue")
        self.assertEqual(self.a.read_text(), "x=2")
        self.s.command("/rollback")
        self.assertEqual(self.a.read_text(), "x=1")

    def test_plan_remains_read_only_after_interruption(self):
        self.s.mode = "plan"
        with (
            patch("continuum_code.core.app.propose", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.s.command("describe a.py")
        fresh = self.session()
        with patch("continuum_code.core.app.propose", return_value=proposal("a.py")):
            fresh.command("/continue")
        self.assertFalse(fresh.pending())
        self.assertEqual(fresh.mode, "plan")
        self.answer.assert_not_called()

    def test_disconnect_resets_grants_and_mode(self):
        self.s.mode = "direct"
        with (
            patch(
                "continuum_code.core.app.propose",
                side_effect=ValueError("LM Studio offline"),
            ),
            self.assertRaises(ValueError),
        ):
            self.s.command("edit a")
        self.assertEqual(self.state(), "paused")
        self.s.model = Model("OpenAI", "external")
        with patch(
            "continuum_code.core.app.propose", return_value=proposal("a.py")
        ) as ask:
            self.s.command("/continue")
            self.assertEqual(ask.call_args.args[0].provider, "LM Studio")
        self.assertEqual(self.s.mode, "isolated")
        self.assertEqual(self.a.read_text(), "x=1")
        self.assertEqual(self.state(), "pending")

    def test_completed_tests_skipped_after_interrupt(self):
        (self.root / "test_example.py").write_text("pass")
        self.answer.side_effect = ["y", KeyboardInterrupt]
        with (
            patch("continuum_code.core.app.test", return_value=(True, "OK")),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.stage("a.py")
        self.assertEqual(self.state(), "paused")
        self.answer.side_effect = None
        self.answer.return_value = "y"
        with (
            patch("continuum_code.core.app.test", side_effect=AssertionError),
            patch("continuum_code.core.app.propose", side_effect=AssertionError),
        ):
            self.session().command("/continue")
        self.assertEqual(self.a.read_text(), "x=2")
        self.assertEqual(self.state(), "completed")

    def test_changed_snapshot_requires_new_permission(self):
        (self.root / "test_example.py").write_text("pass")
        self.answer.side_effect = ["y", "n"]
        with patch("continuum_code.core.app.test", return_value=(True, "OK")):
            self.stage("a.py")
        self.b.write_text("x=3")
        self.answer.side_effect = None
        with patch("continuum_code.core.app.test", side_effect=AssertionError):
            self.session().command("/continue")
        self.assertIn("Run unittest", self.answer.call_args.args[0])
        self.assertEqual(self.a.read_text(), "x=1")

    def test_cancel_and_discard(self):
        self.stage("a.py")
        self.s.command("/cancel")
        self.assertEqual(self.state(), "cancelled")
        self.assertTrue(self.s.pending())
        with self.assertRaises(ValueError):
            self.s.command("/continue 1")
        self.answer.return_value = "y"
        self.s.command("/discard")
        self.answer.return_value = "n"
        self.stage("b.py")
        self.answer.return_value = "y"
        self.s.command("/discard")
        self.assertEqual(self.state(2), "cancelled")
        self.assertEqual(self.b.read_text(), "x=1")

    def test_rollback_one_task_and_denial(self):
        self.answer.return_value = "y"
        self.stage("a.py")
        self.stage("b.py")
        self.answer.return_value = "n"
        self.s.command("/rollback 1")
        self.assertEqual(self.a.read_text(), "x=2")
        self.answer.return_value = "y"
        self.s.command("/rollback 1")
        self.assertEqual(self.a.read_text(), "x=1")
        self.assertEqual(self.b.read_text(), "x=2")
        self.assertEqual(self.state(2), "completed")
        self.s.command("/rollback")
        self.assertEqual(self.b.read_text(), "x=1")

    def test_abort_whole_rollback_on_conflict(self):
        self.answer.return_value = "y"
        self.stage("a.py", "b.py")
        self.a.write_text("manual")
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.s.command("/rollback")
        self.assertEqual(self.b.read_text(), "x=2")
        self.assertEqual(self.a.read_text(), "manual")

    def test_isolate_projects_and_filter_secrets(self):
        with (
            patch("continuum_code.core.app.propose", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.s.command("check token=hidden-test-value")
        self.s.command("/tasks")
        self.assertNotIn("hidden-test-value", self.out.getvalue())
        with self.assertRaisesRegex(ValueError, "Sensitive"):
            self.s.command("/continue")
        other = self.root.parent / "other"
        other.mkdir()
        session = self.session(other)
        for cmd in ("/continue 1", "/cancel 1", "/rollback 1"):
            with self.assertRaisesRegex(ValueError, "not found"):
                session.command(cmd)

    def test_no_concurrent_takeover(self):
        other = self.session()
        with tasks.execute(self.s, "ongoing", False):
            self.assertEqual(self.state(), "running")
            for cmd in ("/continue 1", "/cancel 1", "/rollback 1"):
                with self.assertRaisesRegex(ValueError, "another terminal"):
                    other.command(cmd)

    def test_pause_restore_partial_and_manual_conflict(self):
        self.stage("a.py", "b.py")
        self.answer.return_value = "y"
        self.s.command("/apply a.py")
        self.s.command("/pause Work")
        self.assertEqual(self.state(), "paused")
        self.b.write_text("manual")
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.s.command("/continue")
        self.assertEqual(self.b.read_text(), "manual")
        self.assertEqual(self.a.read_text(), "x=2")
