"""Plain requests that need no model, and the ones that must still reach it."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from continuum_code.core import intents

ASKED = {
    "undo": """
        Deshaz eso; deshazlo; Revierte el último cambio.; Déjalo como estaba; dejalo
        como estaba antes; no me gusta, deshazlo; por favor deshaz los últimos cambios;
        ¿Puedes deshacer eso?; regresa todo como estaba; regrésalo como estaba; quita
        lo último; oye deshaz lo que hiciste; revierte los cambios; deshaz el último
        cambio de a.py; Undo that; undo; Revert the last change; Put it back how it was;
        change it back to the way it was; undo the last change to src/a.py; can you undo
        that please?; go back to the previous version; roll that back; cancela lo que hiciste; no, quítalo,
        déjalo como antes; please put everything back; no me gusta, vuelve a lo de antes;
        never mind, undo it; regresa todo como estaba antes; that looks bad, revert;
        me equivoqué, deshaz el cambio; quedó horrible, vuelve atrás
    """,
    "redo": """
        rehaz el cambio; recupera el cambio que deshice; redo; redo that
    """,
    "test": """
        corre las pruebas; Corre los tests; ejecuta todas las pruebas; vuelve a correr
        las pruebas; ¿pasan las pruebas?; puedes ejecutar las pruebas del proyecto?; run
        the tests; run tests; please run my unit tests again; do the tests pass?; run all
        tests; checa si pasan los tests; check if the tests still pass; corre los tests a ver
        qué sale
    """,
    "doctor": """
        revisa patchdawn; abre el modo doctor; comprueba que PatchDawn funcione bien;
        doctor; check that PatchDawn works; run doctor
    """,
    "delete": """
        borra a.py; Elimina el archivo src/a.py; borra a.py, b.py y c.py; por favor borra
        `notas viejas.txt`; delete a.py and b.py; please remove the file a.py; get rid of a.py
    """,
    "move": """
        renombra a.py a b.py; mueve a.py a la carpeta src; mueve a.py a src/util/a.py;
        move a.py to src/; rename a.py to b.py; move a.py to the lib folder; cámbiale el nombre a a.py, que se
        llame main.py; put a.py inside the src folder; pon a.py en la carpeta src
    """,
    "run": """
        ejecuta a.py; corre el archivo main.py; run main.py; run the script src/x.js;
        python3 a.py; corre a.py y dime qué sale; run a.py and show me the
        output
    """,
}
# Work for the model, questions, and words that only look like an operation.
MODEL = """
    no deshagas eso; no lo deshagas; don't undo that; do not run the tests; cómo deshago
    un commit en git?; how do I undo a commit?; deshaz eso y ponlo en verde; undo that and
    make it green; add an undo button; agrega un botón de deshacer; no borres nada; no
    borres a.py; nunca borres a.py; borra la función total de a.py; borra los comentarios
    de a.py; borra a.py de la lista de imports; delete the last line; elimina el error de
    login.py; renombra la función area a rectangle_area; corre las pruebas y arregla lo
    que falle; escribe pruebas para a.py; crea pruebas; haz que las pruebas pasen; make
    the tests pass; run faster; ejecuta la función total; mueve el botón a la derecha;
    move the button to the left; quita el botón; remove the header; gracias; pon el título
    en azul; run a marathon; revisa mi código; check my code; undo the login changes in
    the header; explain how to run main.py; dime cómo se ejecuta a.py; qué hace a.py; si
    borra a.py qué pasa?; revierte la lista; no; quítalo; no me gusta; put a.py in
    b.py; cancela el pedido; reverse the list; go back to the menu when it ends; haz que
    el juego vuelva atrás; mete el código de a.py en b.py; make sure the tests cover zero; if it fails, revert; when the user cancels, undo; change the title, undo;
    en el editor, deshacer; corre a.py y arregla el error
"""


def phrases(text):
    return [" ".join(p.split()) for p in text.split(";") if p.strip()]


class Intents(unittest.TestCase):
    def test_exact_requests_in_two_languages(self):
        for kind, text in ASKED.items():
            for said in phrases(text):
                with self.subTest(said=said):
                    found = intents.read(said)
                    self.assertIsNotNone(found)
                    self.assertEqual(found.kind, kind)

    def test_everything_else_reaches_the_model(self):
        for said in phrases(MODEL):
            with self.subTest(said=said):
                self.assertIsNone(intents.read(said))

    def test_long_and_strange_text_is_never_an_operation(self):
        for said in (
            "",
            " ",
            "undo\nthat",
            "borra " + "a" * 300 + ".py",
            "undo\x1b[2J",
        ):
            self.assertIsNone(intents.read(said))

    def test_names_keep_their_capital_letters_and_accents(self):
        self.assertEqual(intents.read("Borra Día.TXT").names, ("Día.TXT",))
        found = intents.read("move src/App.js to Lib/")
        self.assertEqual((found.names, found.target), (("src/App.js",), "Lib/"))


class Commands(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.waiting = {}
        self.session = SimpleNamespace(
            root=self.root,
            profile=SimpleNamespace(chat=False),
            pending=lambda: self.waiting,
        )

    def test_each_request_becomes_one_command(self):
        for said, wanted in (
            ("deshaz eso", "/undo"),
            ("deshaz el último cambio de a.py", "/undo a.py"),
            ("redo that", "/redo"),
            ("corre las pruebas", "/test"),
            ("borra a.py y b.py", "/delete a.py b.py"),
            ('borra "mis notas.txt"', '/delete "mis notas.txt"'),
            ("mueve a.py a la carpeta src", "/move a.py src/"),
            ("ejecuta a.py", "/run a.py"),
        ):
            with self.subTest(said=said):
                self.assertEqual(intents.command(self.session, said), wanted)

    def test_code_with_a_dot_is_not_a_file(self):
        for said in ("borra session.user", "move main.box to side.left"):
            self.assertIsNone(intents.command(self.session, said))
        (self.root / "session.user").write_text("x")
        self.assertEqual(
            intents.command(self.session, "borra session.user"), "/delete session.user"
        )

    def test_undo_means_the_proposal_while_one_waits(self):
        self.waiting = {"a.py": ("old", "new")}
        self.assertEqual(intents.command(self.session, "undo that"), "")
        self.assertEqual(
            intents.command(self.session, "undo the last change to b.py"), "/undo b.py"
        )

    def test_a_chat_without_a_project_never_touches_files(self):
        self.session.profile.chat = True
        self.assertIsNone(intents.command(self.session, "borra a.py"))
        self.session.profile.chat = False
        self.assertIsNone(intents.command(self.session, "/undo"))


if __name__ == "__main__":
    unittest.main()
