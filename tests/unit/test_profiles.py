import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, profiles
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "a.py").write_text("x = 555")
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.root / "private"))
        )
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(Budget, "for_model", return_value=Budget()))
        self.ask = self.enterContext(
            patch.object(
                providers,
                "ask",
                return_value={"reply": "Hello!", "edits": [], "read": ""},
            )
        )
        self.s = app.Session(self.project)
        self.addCleanup(lambda: self.s.store.db.close())

    def test_profiles_scope_permissions_and_history(self):
        s = self.s
        s.log("user", "balanced secret", kind="request")
        s.save()
        first = s.store.id
        s.mode = "direct"
        s.command("/profile Developer")
        self.assertEqual(s.mode, "isolated")
        self.assertIsNone(s.store.latest_id())
        with self.assertRaises(ValueError):
            s.store.load(first)
        self.assertEqual(app.multi_workspace.project(s, "home"), self.project)
        s.command("hola")
        self.assertIn(
            "exclusively on software", self.ask.call_args.args[1][0]["content"]
        )
        s.command("/profile Balanced")
        s.command("/resume")
        self.assertEqual(s.history[0]["content"], "balanced secret")

    def test_projectless_start_and_no_tools_even_when_model_requests_them(self):
        with (
            patch("builtins.input", return_value="c"),
            patch.object(app, "snapshot", side_effect=AssertionError),
        ):
            s = app.start_session()
            self.addCleanup(s.store.db.close)
            s.welcome()
            self.assertIsNone(s.project_root)
            self.assertEqual(s.files, {})
            self.ask.return_value.update(
                read="a.py", edits=[{"file": "a.py", "before": "", "after": "danger"}]
            )
            s.command("abre el archivo en finder")
            self.assertEqual(s.pending(), {})
            self.assertNotIn("a.py", str(self.ask.call_args.args[1]))
            self.assertEqual(len(s.history), 2)
            self.assertEqual(s.mode, "plan")
            for command in (
                "/apply",
                "/read a.py",
                "/permissions full",
                "/test",
                "/mcp",
                "/workspace list",
            ):
                with self.assertRaises(ValueError):
                    s.command(command)
            s.command("/new")
            s.command("/resume")
            self.assertEqual(s.history[-1]["content"], "Hello!")

    def test_custom_instructions_and_model_survive_restart(self):
        s = self.s
        with patch.object(
            app.view, "ask", side_effect=["Maestro", "3", "Explícame con ejemplos"]
        ):
            s.command("/profile new")
        s.model = providers.Model("Ollama", "local-test")
        s.command("/profile model")
        s.command("¿Qué es la gravedad?")
        self.assertIn(
            "Explícame con ejemplos", self.ask.call_args.args[1][0]["content"]
        )
        self.assertNotIn("555", str(self.ask.call_args.args[1]))
        s.command("/profile Balanced")
        self.assertEqual(s.root, self.project)
        with patch.object(app.view, "ask", return_value="maestro"):
            s.command("/settings Profiles")
        self.assertEqual(s.model.name, "local-test")
        s.command("/resume")
        self.assertEqual(s.model.name, "local-test")
        self.assertEqual(len(s.history), 2)
        s.command("/profile reset")
        self.assertFalse(profiles.choose("Maestro").model)
        self.assertEqual(
            (self.root / "private/profiles.json").stat().st_mode & 0o777, 0o600
        )

    def test_guard_profile_and_pending_changes(self):
        with self.assertRaises(ValueError):
            profiles.save(profiles.Profile("developer", "Companion", "Test", "a" * 32))
        with self.assertRaises(ValueError):
            profiles.save(
                profiles.Profile("Other", "Balanced", "Test", "b" * 32, "external", "m")
            )
        self.s.files["a.py"] = "pending"
        with self.assertRaises(ValueError):
            self.s.command("/profile Companion")
        self.assertTrue(self.s.pending())

    def test_settings_and_custom_edit(self):
        s = self.s
        with patch.object(app.view, "ask", side_effect=["new", "Calm", "3", "Brief."]):
            s.command("/settings profiles")
        uid = s.profile.uid
        with patch.object(app.view, "ask", side_effect=["Tutor", "Use examples"]):
            s.command("/profile edit")
        self.assertEqual(profiles.choose("Tutor").uid, uid)
        self.assertEqual(s.profile.prompt, "Use examples")
