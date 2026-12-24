"""Command discovery is local, limited to the active profile and never a grant."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import profiles
from continuum_code.core.app import COMMANDS, Session
from continuum_code.terminal import console_view as view
from continuum_code.terminal import discovery


class CommandDiscovery(unittest.TestCase):
    def test_each_command_is_listed_once_and_enter_keeps_its_exact_name(self):
        names = [name for _, group in discovery.groups(COMMANDS) for name in group]
        self.assertCountEqual(names, list(COMMANDS))
        self.assertLessEqual(discovery.KEYWORDS.keys(), COMMANDS.keys())
        self.assertLessEqual(discovery.EXAMPLES.keys(), COMMANDS.keys())
        for name in COMMANDS:
            with self.subTest(command=name):
                ui = view.Composer()
                ui.commands = COMMANDS
                ui.text = name
                self.assertTrue(ui.edit("\r"))
                self.assertEqual(ui.text, name)

    def test_keyword_typo_and_prefix_are_previewed_before_dispatch(self):
        for query, target in [
            ("/nombre", "/rename"),
            ("/tema", "/theme"),
            ("/modelo", "/model"),
            ("/configuración", "/settings"),
            ("/chast", "/chats"),
            ("/appl", "/apply"),
            ("/exi", "/exit"),
            ("/CHATS", "/chats"),
        ]:
            with self.subTest(query=query):
                ui = view.Composer()
                ui.commands = COMMANDS
                ui.text = query
                self.assertIn("Enter to fill", ui.menu_hint(ui.choices()))
                self.assertFalse(ui.edit("\r"))
                self.assertEqual(ui.text, target)
                self.assertIn("Enter to run", ui.menu_hint([]))
                self.assertTrue(ui.edit("\r"))

    def test_escape_tab_and_arguments(self):
        ui = view.Composer()
        ui.commands = COMMANDS
        ui.text = "/historial"
        ui.edit("\x1b")
        self.assertFalse(ui.choices())
        self.assertEqual(ui.text, "/historial")
        ui.dismiss = False
        self.assertFalse(ui.edit("\t"))
        self.assertEqual(ui.text, "/history")
        ui.edit(" ")
        self.assertFalse(ui.choices())
        self.assertIn("/history 1", ui.menu_hint([]))
        ui.text = "/rename My chat"
        self.assertTrue(ui.edit("\r"))
        self.assertEqual(ui.text, "/rename My chat")


class FirstSession(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(tmp / "data")))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(
            patch("continuum_code.models.providers.request", side_effect=AssertionError)
        )
        self.project = tmp / "Example"
        self.project.mkdir()
        self.s = Session(self.project)
        self.addCleanup(self.s.store.db.close)

    def output(self, command):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(command)
        return out.getvalue()

    def test_help_by_intent_and_safe_recovery(self):
        basic = self.output("/help")
        self.assertIn("/chats", basic)
        self.assertIn("/help all", basic)
        self.assertNotIn("/fleet", basic)
        all_commands = self.output("/help all")
        self.assertIn("Conversations", all_commands)
        for cmd in COMMANDS:
            self.assertIn(cmd, all_commands)
        self.assertIn("/theme", self.output("/help tema"))
        self.assertIn("/settings Banner", self.output("/help theme"))
        self.assertIn("/setup", self.output("/help /model"))
        self.assertIn("/rename", self.output("/nombre"))
        self.assertIn("/chats", self.output("/chast"))
        self.assertNotIn("private", self.output("/help /private/path"))
        self.assertIn("/help", self.output("/xyzxyz"))
        self.assertIsNone(self.s.store.id)

    def test_help_can_close_without_leaving_or_changing_chat(self):
        with patch.object(view, "details", side_effect=KeyboardInterrupt):
            self.assertIn("Back to chat", self.output("/help all"))
        self.assertIsNone(self.s.store.id)
        self.assertFalse(self.s.pending())

    def test_companion_shows_chat_controls_only(self):
        self.s = Session(None, profile=profiles.Profile("Companion", "Companion"))
        self.addCleanup(self.s.store.db.close)
        self.assertNotIn("/files", self.output("/help"))
        self.assertNotIn("/apply", self.output("/help start"))
        self.assertNotIn("/apply", self.output("/help all"))
        self.assertNotIn("/apply", self.output("/help aplicar"))
        self.assertIn("/profile", self.output("/help /read"))
        self.assertIn("/chats", self.output("/chast"))
        self.assertIn("New chat", self.output("/status"))
        with self.assertRaises(ValueError):
            self.output("/apply")
        self.assertFalse(self.s.pending())

    def test_rename_and_search_prompts_can_be_cancelled(self):
        self.s.interactive = True
        self.s.log("user", "Miércoles de pizza", kind="request")
        self.s.save()
        with patch.object(view, "ask", return_value="Astronomía"):
            self.assertIn("Astronomía", self.output("/rename"))
        rev = self.s.store.rev
        for cancel in ("", KeyboardInterrupt):
            with patch.object(view, "ask", side_effect=[cancel, cancel]):
                self.assertIn("unchanged", self.output("/rename"))
                self.output("/history search")
        self.assertEqual(self.s.store.rev, rev)
        self.assertIn("Astronomía", self.output("/status"))
        with patch.object(view, "ask", return_value="pizza"):
            self.assertIn("Matching entries · 1", self.output("/history search"))
        self.assertIn("Astronomía", self.output("/chats astronomia"))
        self.assertIn("Miércoles", self.output("/chats miercoles"))
        with self.assertRaises(ValueError):
            self.s.store.resolve_chat("Astronomia")
