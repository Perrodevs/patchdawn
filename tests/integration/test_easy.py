"""Every function can be reached without its command, and nothing runs by surprise."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, profiles
from continuum_code.models.providers import Model
from continuum_code.terminal import easy


class Easy(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.project = base / "project"
        self.project.mkdir()
        (self.project / "a.py").write_text("x = 1\n")
        self.yes = self.enterContext(
            patch("continuum_code.core.app.yes", return_value=True)
        )
        self.ask = self.enterContext(patch.object(easy.view, "ask", return_value=""))
        self.votes = []
        self.judge = self.enterContext(
            patch.object(easy, "ask_model", side_effect=self.reply)
        )
        self.s = self.open(None)

    def open(self, root):
        profile = None if root else profiles.Profile("Companion", "Companion")
        session = app.Session(root, profile=profile)
        session.model = Model("LM Studio", "m")
        session.interactive = True
        self.addCleanup(session.store.db.close)
        return session

    def reply(self, model, messages, **options):
        """Choose a function by its description, then a reading."""
        vote = self.votes.pop(0)
        if "reading" in options["shape"]["properties"]:
            return {"reading": vote}
        if isinstance(vote, Exception):
            raise vote
        menu = messages[0]["content"].splitlines()
        number = next((m.split(".")[0] for m in menu if vote and vote in m), "none")
        return {"function": number}

    def run_line(self, line, session=None):
        with redirect_stdout(io.StringIO()) as out:
            (session or self.s).command(line)
        return out.getvalue()

    def test_a_message_offers_the_function_and_asks_first(self):
        self.votes = ["change the background", "A"]
        with (
            patch.object(self.s, "converse") as talk,
            patch.object(app.settings, "shortcut") as opened,
        ):
            self.run_line("quiero otro paisaje de fondo")
            self.assertIn("Use /theme? No sends", self.yes.call_args[0][0])
            opened.assert_called_once()
            talk.assert_not_called()
            # A no sends the same words to the model and is remembered.
            self.yes.return_value = False
            for _ in range(2):
                self.votes = ["change the background", "A"]
                self.run_line("quiero otro paisaje de fondo")
            self.assertEqual(self.yes.call_count, 2)
            self.assertEqual(talk.call_count, 2)
            opened.assert_called_once()

    def test_a_doubt_leaves_a_hint_and_never_stops_the_message(self):
        self.votes = ["change the background", "B"]
        with patch.object(self.s, "converse") as talk:
            text = self.run_line("quiero otro paisaje de fondo")
        self.assertIn("If you meant PatchDawn · /theme", text)
        self.yes.assert_not_called()
        talk.assert_called_once()

    def test_messages_for_the_model_are_not_judged(self):
        with patch.object(self.s, "converse") as talk:
            for line in (
                "hola",
                "sigue",
                "¿qué es un tema?",
                "cambia el color del botón a rojo",
                "change the page background to blue",
                "cambia el tema " * 9,
                "cambia el tema de /tmp/a",
            ):
                self.run_line(line)
            self.judge.assert_not_called()
            self.assertEqual(talk.call_count, 7)
            self.votes = [""]
            self.assertEqual(self.run_line("quiero cambiar de trabajo hoy"), "")

    def test_in_a_project_files_are_work_for_the_model(self):
        project = self.open(self.project)
        for line in (
            "add a file",
            "crea un archivo nuevo",
            "guarda esto en un archivo",
        ):
            self.assertEqual(easy.wish(project, line), ("", False))
        self.judge.assert_not_called()

    def test_without_a_judge_only_clear_words_count(self):
        down = ValueError("No model.")
        for line, wanted in (
            ("cambia el tema", ("/theme", True)),
            ("quiero otro paisaje de fondo nuevo", ("", False)),
        ):
            self.votes = [down]
            self.assertEqual(easy.wish(self.s, line), wanted)

    def test_a_script_never_gets_an_offer(self):
        self.s.interactive = False
        with patch.object(self.s, "converse") as talk:
            self.run_line("cambia el tema")
        talk.assert_called_once()
        self.judge.assert_not_called()

    def test_every_function_of_the_menu_exists(self):
        for text in easy.MENU:
            self.assertIn(text.strip().split()[0], app.COMMANDS)
        for text in [*easy.MISSING, *easy.NEXT]:
            self.assertIn(text.split()[0], app.COMMANDS)
        for steps in easy.NEXT.values():
            for _, line in steps:
                self.assertIn(line.split()[0], app.COMMANDS)

    def test_a_command_without_its_word_asks_for_it(self):
        with patch.object(self.s, "converse") as talk:
            self.ask.return_value = "por qué llueve"
            self.run_line("/btw")
            talk.assert_called_once_with("por qué llueve", transient=True)
            self.ask.return_value = ""
            self.assertIn("Nothing was done", self.run_line("/btw"))
            talk.assert_called_once()
        project = self.open(self.project)
        self.ask.return_value = "a.py"
        text = self.run_line("/read", project)
        self.assertIn("a.py", text)
        self.assertIn("x = 1", text)
        self.assertTrue(project.interactive)
        # A command of another profile keeps its own explanation.
        with self.assertRaisesRegex(ValueError, "Chat only"):
            self.s.command("/read")

    def test_a_list_ends_with_the_next_steps(self):
        project = self.open(self.project)
        self.ask.side_effect = ["1", "terminar la tienda", *[""] * 20]
        text = self.run_line("/goal", project)
        self.assertIn("1  Write a plan myself", text)
        self.assertNotIn("/goal retry", text)
        self.assertIn("achieve", str(self.ask.call_args_list[1]))
        self.ask.side_effect = ["9"]
        self.assertIn("from 1 to 2", self.run_line("/export", project))
        self.ask.side_effect = [KeyboardInterrupt]
        self.run_line("/eval", project)

    def test_studying_starts_with_a_document(self):
        with (
            patch.object(app.study.library, "command") as add,
            patch.object(app.study.answers, "require_local"),
        ):
            self.run_line("/study")
        self.assertEqual(add.call_args[0][1], "add")
        self.yes.return_value = False
        self.assertIn("made from your documents", self.run_line("/study"))
        self.assertNotIn("/library add", self.run_line("/library"))

    def test_quiet_commands_say_something(self):
        project = self.open(self.project)
        for line, said in (
            ("/backups", "No backups"),
            ("/discard", "No pending"),
            ("/plan", "only reads"),
        ):
            self.assertIn(said, self.run_line(line, project))

    def test_syntax_becomes_a_list(self):
        lines = easy.explain("Use /offline, /offline on or /offline off.")
        self.assertEqual(
            lines[1:4], ["    /offline", "    /offline on", "    /offline off"]
        )
        self.assertIn("/help offline", lines[-1])
        for text in ("File not found.", "Use /apply or /discard first."):
            self.assertEqual(easy.explain(text), ["  × " + text])
