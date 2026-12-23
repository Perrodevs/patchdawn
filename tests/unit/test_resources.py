import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.agents import parallel_edits
from continuum_code.core import task_resources as resources
from continuum_code.core.app import Session, changes
from continuum_code.models import providers
from continuum_code.models.providers import Model


class Limits(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "private")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        project = root / "demo"
        project.mkdir()
        self.app = Session(project)
        self.addCleanup(self.app.store.db.close)

    def test_route_is_local_scoped_and_restored_after_failure(self):
        previous = self.app.model = Model("OpenAI", "example")
        with (
            patch("continuum_code.terminal.console_view.ask", side_effect=["2", "1"]),
            patch("continuum_code.core.app.models", return_value=["demo"]),
        ):
            self.app.command("/route team")

        def query(session, *args):
            self.assertEqual(session.model, Model("Ollama", "demo"))
            raise KeyboardInterrupt

        with (
            patch("continuum_code.core.app.team_command", side_effect=query),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.app.command("/team")
        self.assertIs(self.app.model, previous)
        self.assertIsNone(resources.current.get())
        self.app.command("/route team reset")
        self.assertFalse(self.app.routes)
        with (
            patch("continuum_code.terminal.console_view.ask", return_value="2"),
            patch("continuum_code.core.app.pick_model", return_value=previous),
            self.assertRaises(ValueError),
        ):
            self.app.command("/route agents")
        self.assertFalse(self.app.routes)

    def test_per_command_caps_local_and_vision(self):
        self.app.preferences.update({"model_calls": 1, "output_cap": 512})
        with (
            resources.measure(self.app),
            patch(
                "continuum_code.models.providers.request",
                return_value={
                    "choices": [
                        {"message": {"content": '{"reply":"ok","edits":[],"read":""}'}}
                    ]
                },
            ) as send,
        ):
            providers.ask(Model(), [])
            self.assertEqual(send.call_args.args[2]["max_tokens"], 512)
            with self.assertRaisesRegex(ValueError, "call limit"):
                providers.ask(Model(), [])
            with (
                patch(
                    "continuum_code.models.providers.vision_available",
                    return_value=True,
                ),
                self.assertRaisesRegex(ValueError, "call limit"),
            ):
                providers.vision_review(Model(), "")
            self.assertEqual(send.call_count, 1)
        self.app.command("/resources")
        self.assertIn("1/1", self.out.getvalue())
        with resources.measure(self.app):
            self.assertEqual(resources.reserve(1, 200), 200)

    def test_incomplete_plan_blocked_before_consent(self):
        self.app.preferences.update({"model_calls": 1})
        (self.app.root / "code.py").write_text("value=1")
        with patch("continuum_code.core.app.yes") as confirm:
            for cmd in (
                "/agents run code.py",
                "/team code.py | adjust",
                "/parallel code.py | x | code.py | y",
            ):
                with (
                    self.subTest(cmd=cmd),
                    self.assertRaisesRegex(ValueError, "call limit"),
                ):
                    self.app.command(cmd)
            confirm.assert_not_called()
        self.assertFalse(self.app.store.unfinished())
        self.assertFalse(self.app.pending())

    def test_both_slots_required_before_start(self):
        self.app.preferences.update({"model_calls": 1})
        with (
            resources.measure(self.app),
            patch("continuum_code.agents.parallel_edits.run_pair") as run,
            self.assertRaisesRegex(ValueError, "call limit"),
        ):
            parallel_edits.isolated_edits(Model(), [], {}, changes, self.app.root)
        run.assert_not_called()

    def test_window_and_peak_apply_before_network(self):
        self.app.preferences.update({"model_seconds": 30, "client_mb": 64})
        with (
            resources.measure(self.app) as m,
            patch("continuum_code.models.providers.request") as send,
        ):
            with (
                patch("continuum_code.core.task_resources.peak_mb", return_value=65),
                self.assertRaisesRegex(ValueError, "memory budget"),
            ):
                providers.ask(Model(), [])
            with patch("continuum_code.core.task_resources.peak_mb", return_value=10):
                m.reserve(1, 500)
                m.started -= 32
                with self.assertRaisesRegex(ValueError, "time budget"):
                    providers.ask(Model(), [])
            send.assert_not_called()

    def test_external_post_must_match_explicit_destination(self):
        dest = providers.endpoint("OpenAI")[0]
        with patch("http.client.HTTPSConnection") as conn:
            for approved in (None, dest._replace(netloc="other.example")):
                with self.assertRaises(ValueError):
                    providers.request(
                        "OpenAI",
                        dest.path,
                        {"model": "example"},
                        approved_destination=approved,
                    )
            conn.assert_not_called()


class Activity(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(root / "private")))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        project = root / "demo"
        project.mkdir()
        self.app = Session(project)
        self.addCleanup(self.app.store.db.close)

    def test_activity_is_bounded_private_and_not_in_history(self):
        from continuum_code.core import activity
        from continuum_code.core.app import yes

        def perform(*args):
            activity.role("Architecture")
            yes("private file approval")
            raise ValueError("private error")

        with (
            patch("continuum_code.core.app.team_command", side_effect=perform),
            patch("builtins.input", return_value="n"),
        ):
            for _ in range(10):
                with self.assertRaises(ValueError):
                    self.app.command("/team private argument")
        self.assertIsNone(activity.active.get())
        self.assertEqual(len(self.app.recent), 8)
        self.app.command("/activity")
        text = self.out.getvalue()
        self.assertIn("Architecture → declined", text)
        self.assertIn("stopped · ValueError", text)
        self.assertNotIn("private", text)
        self.assertFalse(self.app.history)

    def test_cancel_is_distinct_from_failure(self):
        with (
            patch.object(self.app, "run", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            self.app.command("secret")
        self.app.command("/activity")
        self.assertIn("chat · cancelled", self.out.getvalue())
        self.assertNotIn("secret", self.out.getvalue())
