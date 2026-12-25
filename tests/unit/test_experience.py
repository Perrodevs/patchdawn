"""Interface choices never open access, mutate chats or run project commands."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, profiles
from continuum_code.terminal import (
    console_view,
    experience,
    language,
    settings,
    terminal_ui,
)


class Views(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.root / "state"
        self.enterContext(
            patch.dict(
                os.environ,
                HOME=str(self.root),
                CONTINUUM_HOME=str(self.data),
                LANG="en_US.UTF-8",
                LC_ALL="",
                LC_MESSAGES="",
                NO_COLOR="1",
            )
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(console_view, "_active", None))
        project = self.root / "src"
        project.mkdir()
        self.s = app.Session(project)
        self.addCleanup(self.s.store.db.close)
        self.pref = self.data / "experience"

    def choose(self, key, name="View"):
        with patch.object(console_view, "ask", return_value=key):
            self.s.command("/settings " + name)

    def test_legacy_and_reset(self):
        def welcome():
            with redirect_stdout(io.StringIO()) as buf:
                terminal_ui.Terminal().simple_welcome(self.s)
            return buf.getvalue()

        self.assertIsNone(experience.current())
        original = welcome()
        self.assertFalse(self.pref.exists())
        self.choose("1")
        self.assertIn("/plan", welcome())
        self.assertEqual(self.pref.stat().st_mode & 0o777, 0o600)
        self.choose("4")
        self.assertFalse(self.pref.exists())
        self.assertEqual(welcome(), original)

    def test_all_levels_preserve_engine_and_preferences(self):
        s = self.s
        cmds = s.available_commands().copy()
        original = (
            s.permission,
            s.profile,
            s.model,
            dict(s.preferences.options),
            list(s.history),
        )
        for i, first in enumerate(("/help", "/project", "/agents"), 1):
            self.choose(str(i))
            self.assertEqual(experience.shortcuts(s)[0][0], first)
            self.assertEqual(s.available_commands(), cmds)
            for cmd, _ in experience.shortcuts(s):
                self.assertIn(cmd.split()[0], cmds)
            self.assertEqual(
                (s.permission, s.profile, s.model, s.preferences.options, s.history),
                original,
            )
            self.assertIn("/help", terminal_ui.message_hint(40))
            for width in (8, 40, 80, 120):
                self.assertLessEqual(len(terminal_ui.message_hint(width)), width)

    def test_companion_never_offers_project_actions(self):
        s = self.s
        s.profile = profiles.Profile(name="Companion", base="Companion")
        self.assertTrue(s.profile.chat)
        for i in ("1", "2", "3"):
            self.choose(i)
            self.assertIn("/help all", dict(experience.shortcuts(s)))
            self.assertNotIn("/nodes", dict(experience.shortcuts(s)))
            self.assertNotIn("/diff", dict(experience.shortcuts(s)))
            self.assertNotIn("/plan", experience.intro(s))

    def test_language_independent_picker_and_row(self):
        language.save("es")
        self.choose("2", "Vista")
        self.assertEqual(experience.title(), "Desarrollo")
        menu = settings.Menu(self.s, "General")
        menu.search = "vista"
        self.assertEqual(menu.rows()[0][:2], ("experience", "Vista"))
        self.assertEqual(menu.value("experience"), "Desarrollo")
        self.assertEqual(menu.handle("\n"), "experience")
        self.choose("", "Vista")
        language.save("en")
        self.assertEqual(experience.title(), "Development")
        self.assertEqual(self.pref.read_bytes(), b"developer\n")

    def test_invalid_or_linked_choice_is_not_used_or_overwritten(self):
        self.pref.write_bytes(b"unknown\n")
        self.assertIsNone(experience.current())
        with self.assertRaises(ValueError):
            self.choose("wrong")
        self.pref.unlink()
        out = self.root / "other"
        out.write_bytes(b"advanced\n")
        self.pref.symlink_to(out)
        with self.assertRaises(ValueError):
            self.choose("1")
        self.assertEqual(out.read_bytes(), b"advanced\n")
        self.assertTrue(self.pref.is_symlink())
