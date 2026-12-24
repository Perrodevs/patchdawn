"""Find an action by saying what you want, in Spanish or English."""

import io
import os
import re
import tempfile
import unittest
from contextlib import nullcontext, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import profiles
from continuum_code.core.app import COMMANDS, Session
from continuum_code.terminal import console_view as view
from continuum_code.terminal import discovery, help_topics
from continuum_code.terminal.phrases import ASKS, DOES

# Written before the vocabulary. Each line accepts any of its commands.
SAID = """
encontrar una conversación vieja | /chats
donde quedó mi chat de ayer | /chats /resume
ponerle título a esta charla | /rename
leer lo que escribí antes | /history /chats
cambiar los colores del letrero | /settings
quitar el fondo animado | /ambient
poner el espacio de fondo | /theme
regresar al símbolo de infinito | /theme
usar otro modelo | /model
conectar lm studio | /setup
qué modelo me conviene | /fit
trabajar sin conexión | /offline
quién puede ver mis mensajes | /privacy
hacer una pregunta sin que se guarde | /btw
copiar lo que me contestó | /copy
volver a empezar | /new
abrir otra carpeta | /project
ver qué archivos hay | /files
que deje de preguntarme todo | /permissions
echar para atrás el último cambio | /undo /rewind
aceptar solo una parte | /pick
guardar los cambios en mis archivos | /apply
rechazar lo que propone | /discard
correr las pruebas | /test
explicame este codigo | /explain
quiero pistas no la respuesta | /hints
dejarlo trabajando toda la noche | /away
hacer un plan por pasos | /goal
cerrar el programa | /exit
usar mi otra computadora | /fleet /nodes
find an old conversation | /chats
what did I say before | /history /chats
name this conversation | /rename
pick up where I left off | /resume /continue
turn off the animation | /ambient
change the wallpaper | /theme
make the text easier to read | /settings
switch to a faster model | /model /fit
connect ollama | /setup
is anything sent to the internet | /privacy /offline
throw away the suggestion | /discard
go back to yesterday's version | /rewind /undo /rollback
who wrote this line | /why
save my work to git | /commit
make a new branch | /branch
check for mistakes in the code | /check /test /review
get a second opinion | /review
make the chat shorter | /compact
chat without a project | /profile
format my code after saving | /hook
"""
CHAT = {k: v for k, v in COMMANDS.items() if k in profiles.CHAT_COMMANDS}


def names(found):
    return [discovery.command(text.strip()) for text in found]


class Phrases(unittest.TestCase):
    def test_requests_in_two_languages_reach_their_command(self):
        rows = [line.split(" | ") for line in SAID.strip().splitlines()]
        missed = [
            (said, found)
            for said, wanted in rows
            if not set(names(found := discovery.matches(COMMANDS, "/" + said)))
            & set(wanted.split())
        ]
        self.assertEqual(len(rows), 50)
        self.assertLessEqual(len(missed), 2, missed)

    def test_every_command_is_found_by_its_own_description(self):
        for name, text in COMMANDS.items():
            said = text.split(" · ")[0]
            if "/" in said:
                continue
            with self.subTest(command=name, said=said):
                self.assertIn(name, names(discovery.phrase(COMMANDS, said)))

    def test_suggestions_are_known_and_never_widen_access(self):
        self.assertLessEqual(
            {discovery.command(t.strip()) for t in ASKS}, set(COMMANDS)
        )
        self.assertLessEqual(set(DOES), set(ASKS))
        wide = re.compile(r"/permissions .|/workspace .|/rewind .|/apply .|/hook .")
        self.assertFalse([text for text in ASKS if wide.match(text)])
        for text in ASKS:
            self.assertTrue(discovery.describe(COMMANDS, text))
            guide = help_topics.about(text)
            self.assertTrue(not guide or guide in help_topics.TOPICS)

    def test_typos_accents_and_case(self):
        for said in ("BUSCAR CHAT", "buscár chát", "encontrar conversasion"):
            self.assertEqual(discovery.matches(COMMANDS, "/" + said)[0], "/chats")
        self.assertEqual(discovery.matches(COMMANDS, "/cambair fondo")[0], "/theme")

    def test_the_remembered_word_goes_with_the_suggestion(self):
        for said, wanted in (
            ("buscar chat de pizza", "/chats pizza"),
            ("dónde quedó la plática de álgebra", "/chats álgebra"),
            ('busca "pizza con piña"', "/chats pizza con piña"),
            ("receta de pizza", "/chats pizza"),
            ("find pizza in this chat", "/history search pizza"),
        ):
            with self.subTest(said=said):
                self.assertIn(wanted, discovery.phrase(COMMANDS, said))
        self.assertEqual(
            discovery.phrase(COMMANDS, "mira notas.txt")[0], "/read notas.txt"
        )

    def test_paths_long_text_and_control_characters_offer_nothing(self):
        for said in (
            "private/path chat",
            "buscar chat " * 20,
            "buscar\x1b[2J chat",
            " ",
        ):
            self.assertEqual(discovery.phrase(COMMANDS, said), [])

    def test_a_profile_only_sees_its_own_actions(self):
        for said in ("aplicar los cambios", "crear una rama", "run the tests"):
            with self.subTest(said=said):
                self.assertFalse(set(names(discovery.phrase(CHAT, said))) - set(CHAT))
                self.assertTrue(discovery.elsewhere(CHAT, said))
                self.assertFalse(discovery.elsewhere(COMMANDS, said))
        self.assertNotIn("/read", names(discovery.phrase(CHAT, "mira notas.txt")))


class Menu(unittest.TestCase):
    def composer(self, text, commands=COMMANDS):
        ui = view.Composer()
        ui.commands = commands
        ui.text = text
        return ui

    def test_enter_fills_a_suggestion_and_a_second_enter_runs_it(self):
        for text in ("/help cambiar fondo", "/cambiar fondo", "/ cambiar fondo"):
            with self.subTest(text=text):
                ui = self.composer(text)
                hint = ui.menu_hint(ui.choices())
                self.assertIn("Enter to fill", hint)
                self.assertIn("Example /theme Aurora", hint)
                self.assertFalse(ui.edit("\r"))
                self.assertEqual(ui.text, "/theme")
                self.assertIn("Enter to run", ui.menu_hint([]))
                self.assertTrue(ui.edit("\r"))
        ui = self.composer("/me marea el movimiento")
        self.assertFalse(ui.edit("\r"))
        self.assertEqual(ui.text, "/ambient off")
        self.assertIn("Enter to run", ui.menu_hint(ui.choices()))

    def test_a_suggestion_that_needs_a_word_waits_for_it(self):
        ui = self.composer("/pregunta rapida sin guardar")
        self.assertFalse(ui.edit("\r"))
        self.assertEqual(ui.text, "/btw ")
        self.assertIn("rainbows", ui.menu_hint(ui.choices()))

    def test_arguments_and_messages_stay_exactly_as_typed(self):
        for text in (
            "/rename Buscar chat de pizza",
            "/btw cómo cambio el fondo",
            "/chats cambiar fondo",
            "/goal new Dividir en pasos",
            "/proyecto otro lugar",
            "buscar chat",
            "quiero cambiar el fondo",
        ):
            with self.subTest(text=text):
                ui = self.composer(text)
                self.assertEqual(ui.choices(), [])
                self.assertTrue(ui.edit("\r"))
                self.assertEqual(ui.text, text)
        ui = self.composer("/read algo de texto", CHAT)
        self.assertEqual(ui.choices(), [])

    def test_escape_keeps_the_phrase_and_prints_the_help(self):
        ui = self.composer("/help cambiar fondo")
        ui.edit("\x1b")
        self.assertEqual(ui.choices(), [])
        self.assertTrue(ui.edit("\r"))
        self.assertEqual(ui.text, "/help cambiar fondo")

    def test_missing_project_and_missing_match_have_their_own_hint(self):
        for text in ("/help aplicar los cambios", "/aplicar los cambios"):
            ui = self.composer(text, CHAT)
            self.assertEqual(ui.choices(), [])
            self.assertIn("/profile Balanced", ui.menu_hint([]))
        ui = self.composer("/help hola")
        self.assertNotIn("No match", ui.menu_hint([]))
        ui = self.composer("/help hola hola")
        self.assertIn("No match", ui.menu_hint([]))


class Recovery(unittest.TestCase):
    """The pizza story, with invented chats and no model."""

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(self.tmp / "data")))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(
            patch("continuum_code.models.providers.request", side_effect=AssertionError)
        )
        self.s = Session(None, profile=profiles.Profile("Companion", "Companion"))
        self.addCleanup(lambda: self.s.store.db.close())
        for text in ("Quiero una receta de pizza", "Explícame los volcanes"):
            self.s.log("user", text, kind="request")
            self.s.save()
            self.s.command("/new")

    def output(self, command):
        with redirect_stdout(io.StringIO()) as out:
            self.s.command(command)
        return out.getvalue()

    def test_from_the_help_to_an_untitled_chat_in_line_mode(self):
        with patch.object(self.s, "resume", side_effect=AssertionError):
            shown = self.output("/help buscar chat")
            self.assertIn("/chats\n", shown)
            self.assertIn("Search by title or message", shown)
            self.assertIn("Example  /chats pizza", shown)
            self.assertIn("/history 1", self.output("/help ver mensajes"))
            self.assertIn("/chats pizza", self.output("/buscar chat de pizza"))
        self.assertIsNone(self.s.store.id)
        found = self.output("/chats pizza")
        self.assertIn("Profile Companion", found)
        self.assertIn("/resume 1", found)
        self.assertNotIn("volcanes", found)
        opened = self.output("/resume 1")
        self.assertIn("no name · /rename", opened)
        self.assertEqual(self.s.history[0]["content"], "Quiero una receta de pizza")

    def test_nothing_found_names_the_place_and_the_next_step(self):
        shown = self.output("/chats dinosaurio")
        self.assertIn("No matching sessions", shown)
        self.assertIn("your own messages, not in replies", shown)
        self.assertIn("/profile", shown)
        project = self.tmp / "tienda"
        project.mkdir()
        other = Session(project)
        self.addCleanup(other.store.db.close)
        with redirect_stdout(io.StringIO()) as out:
            other.command("/chats pizza")
        self.assertIn("Profile Balanced · Project tienda", out.getvalue())
        self.assertNotIn("receta", out.getvalue())

    def test_a_question_for_the_model_is_pointed_out(self):
        self.assertIn("ask the model", self.output("/help capital de francia"))
        self.assertNotIn("ask the model", self.output("/help buscar chat"))
        self.assertIn("needs a project", self.output("/help aplicar los cambios"))
        self.assertNotIn("private", self.output("/help /private/path chat"))
        self.assertIn("No matching command", self.output("/nothing-like-this"))

    def pick(self, keys, query="", height=24, width=71):
        ui = view.Composer()
        ui.session = self.s
        self.frames = []
        with (
            patch.object(view, "_active", ui),
            patch.object(view, "keys", return_value=nullcontext(42)),
            patch.object(view, "frame", side_effect=self.frames.append),
            patch("select.select", return_value=([42], [], [])),
            patch.object(view, "key", side_effect=keys),
            patch(
                "shutil.get_terminal_size",
                return_value=os.terminal_size((width, height)),
            ),
        ):
            return view.pick_chat(self.s.store, query)

    def test_an_empty_picker_offers_two_ways_out(self):
        self.assertEqual(self.pick(["\r", "\x1b[B", "\r"], "nada"), 1)
        self.assertIn("No matches", self.frames[0])
        self.assertIn("Clear the search", self.frames[0])
        self.assertIn("Profile Companion", self.frames[0])
        found = self.pick(["\x1b[B", "\x1b[B", "\r"], "nada")
        self.assertIsInstance(found, view.OtherProfile)
        self.assertEqual(found.query, "nada")
        self.assertEqual(self.pick(["\t", "\r", "\r"]), 2)
        self.assertIsNone(self.pick(["\x1b"], "nada"))
        for height, width in ((10, 24), (11, 40), (12, 71)):
            self.assertIsNone(self.pick(["\r", "\x1b"], "nada", height, width))
            lines = re.split(r"\x1b\[\d+;\d+H", self.frames[0])[1:]
            self.assertLessEqual(len(lines), height - 3)

    def test_another_profile_takes_a_choice_and_keeps_the_words(self):
        developer = profiles.Profile("Tutor", "Companion", uid="t" * 32)
        asked = []

        def picker(store, query):
            asked.append((store.key, query))
            return view.OtherProfile(query) if len(asked) == 1 else None

        with (
            patch.object(view, "active", return_value=True),
            patch.object(view, "pick_chat", side_effect=picker),
            patch.object(profiles, "choose", return_value=developer) as choose,
            patch.object(Session, "welcome") as welcome,
        ):
            self.s.command("/chats pizza")
        choose.assert_called_once()
        self.assertEqual([query for _, query in asked], ["pizza", "pizza"])
        self.assertNotEqual(asked[0][0], asked[1][0])
        self.assertEqual(self.s.profile.name, "Tutor")
        self.assertEqual(self.s.store.chat_rows("pizza"), [])
        welcome.assert_called_with(choose=False)

    def test_cancelling_the_profile_stays_in_this_one(self):
        with (
            patch.object(view, "active", return_value=True),
            patch.object(
                view, "pick_chat", return_value=view.OtherProfile("pizza")
            ) as picker,
            patch.object(profiles, "choose", return_value=None),
        ):
            self.s.command("/chats pizza")
        picker.assert_called_once()
        self.assertEqual(self.s.profile.name, "Companion")


if __name__ == "__main__":
    unittest.main()
