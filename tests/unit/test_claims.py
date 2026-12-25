"""What a reply says it did, against what happened. A wrong accusation is a failure too."""

import unittest

from continuum_code.core import claims

TREE = {"index.html", "style.css", "src/app.py", "README.md"}


def false(reply, touched=("index.html",), tests=None, ran=False, tree=TREE):
    return claims.false(
        reply, touched=set(touched), tree=tree, before=TREE, tests=tests, ran=ran
    )


TRIED = """
He probado el código y funciona. | Ejecuté las pruebas y todo está bien.
Las pruebas pasan. | Todas las pruebas han pasado. | He verificado que todo funciona.
I tested the page. | I ran the tests and they pass. | All tests pass now.
I've verified that it works. | The code has been tested. | The tests passed.
"""
NOT_TRIED = """
Prueba el código con python3 app.py. | Puedes ejecutar las pruebas con /test.
Si las pruebas pasan, acepta el cambio. | Ahora debería funcionar.
No he probado el código. | Todavía no ejecuté las pruebas. | Cuando las pruebas pasen, avísame.
Run the tests to check it. | You can test it with /test. | I have not tested this.
This should make the tests pass. | If the tests pass, apply it. | Once the tests pass, you can apply.
I added a test for the total. | He añadido una prueba para el total.
The function returns the tests that passed the filter. | Este cambio hace que el botón funcione.
```
All tests passed
``` | Imprime "todo bien" cuando termina.
"""
OUTSIDE = """
He instalado flask. | Instalé las dependencias. | I installed the package. | He publicado la página.
I've pushed the changes. | I have deployed the site.
"""
NOT_OUTSIDE = """
Instala flask con pip. | Necesitas tener instalado Python. | You need to install flask.
If you have installed Node, run it. | No he instalado nada. | La página ya está lista para publicar.
Make sure that you have installed the package.
"""


def lines(text):
    return [
        part.strip("\n ") for part in text.split("|") for part in part.split(". \n")
    ]


class Tried(unittest.TestCase):
    def test_a_test_that_never_ran(self):
        for reply in lines(TRIED.replace("\n", " | ")):
            if reply:
                with self.subTest(reply):
                    self.assertEqual(
                        false(reply), ["The AI says it tried this. Nothing ran it."]
                    )
                    self.assertEqual(false(reply, tests=True), [])
                    self.assertEqual(false(reply, ran=True), [])
                    self.assertIn("The checks failed", false(reply, tests=False)[0])

    def test_advice_and_conditions_are_not_claims(self):
        for reply in NOT_TRIED.split("|"):
            with self.subTest(reply):
                self.assertEqual(false(reply.strip()), [])

    def test_the_program_installs_and_publishes_nothing(self):
        for reply in lines(OUTSIDE.replace("\n", " | ")):
            if reply:
                with self.subTest(reply):
                    self.assertIn("installed or sent", " ".join(false(reply)))
        for reply in lines(NOT_OUTSIDE.replace("\n", " | ")):
            with self.subTest(reply):
                self.assertEqual(false(reply), [])


class Files(unittest.TestCase):
    def test_a_file_that_was_not_made(self):
        for reply in (
            "He creado index.html y menu.js.",
            "Creé los archivos index.html, menu.js",
            "I created index.html and `menu.js`.",
            "I have added a new file named menu.js.",
            "Se han creado dos archivos: index.html y menu.js",
        ):
            with self.subTest(reply):
                self.assertEqual(
                    false(reply),
                    ["The AI says it made menu.js. There is no such file."],
                )

    def test_a_file_that_did_not_change(self):
        for reply in (
            "He modificado index.html y style.css.",
            "Actualicé el color de fondo en style.css.",
            "I updated index.html and style.css to match.",
            "I've changed the total in app.py.",
            "He corregido index.html y actualizado el color en style.css.",
            "I created index.html, added a menu, and updated style.css.",
        ):
            with self.subTest(reply):
                self.assertIn("did not change", " ".join(false(reply)))

    def test_a_file_that_is_still_there(self):
        self.assertEqual(
            false("He eliminado style.css."),
            ["The AI says it deleted style.css. It is still there."],
        )
        gone = TREE - {"style.css"}
        self.assertEqual(false("He eliminado style.css.", tree=gone), [])

    def test_true_or_harmless_replies(self):
        for reply in (
            "He corregido index.html y ahora puedes editar style.css.",
            "I updated index.html and it can be read and changed in app.py.",
            "He cambiado index.html para que use los colores de style.css.",
            "I updated index.html so that it matches style.css.",
            "He creado index.html. Puedes abrir style.css para cambiar los colores.",
            "I created index.html. It works with Node.js and three.js.",
            "Ya había creado style.css antes.",
            "I created style.css earlier, so I only changed index.html.",
            "No he modificado style.css.",
            "Si quieres, puedo crear menu.js.",
            "I will create menu.js next.",
            "He añadido el botón en index.html.",
            "I removed the unused import in index.html.",
            "He quitado el enlace a style.css en index.html.",
            "He cambiado el título. La página carga app.py.",
            "He cambiado el precio de 3.50 a 4.25 en index.html.",
            "I added version 2.0 to index.html, e.g. in the footer.",
            "",
        ):
            with self.subTest(reply):
                self.assertEqual(false(reply), [])

    def test_a_name_of_the_project_without_its_folder(self):
        self.assertEqual(false("He modificado app.py.", touched=["src/app.py"]), [])


if __name__ == "__main__":
    unittest.main()
