"""What a request names, what a reply claims and what the disk shows."""

import unittest

from continuum_code.core import outcome


class Names(unittest.TestCase):
    def test_new_files_named_in_a_request(self):
        for task, wanted in (
            (
                "Crea una app de notas con notas.py y storage.py que guarde en un JSON",
                ["notas.py", "storage.py"],
            ),
            (
                "Create a page with index.html, style.css and app.js for a to-do list",
                ["index.html", "style.css", "app.js"],
            ),
            ("Crea una API con Node.js en server.js", ["server.js"]),
            ("Create main.py that loads data.json", ["main.py"]),
            (
                "Create a script report.py that saves the result to out.txt",
                ["report.py"],
            ),
            ("crea main.py, no crees utils.py", ["main.py"]),
            ("crea a.py usando b.py", ["a.py"]),
            ("write tests for shop.py in test_shop.py", ["test_shop.py"]),
            ("Escribe pruebas para greet en tests/test_app.py", ["tests/test_app.py"]),
            ("visit example.com and make x.md", ["x.md"]),
            ("Arregla el bug en shop.py", []),
            ("Explica qué hace shop.py", []),
        ):
            with self.subTest(task=task):
                self.assertEqual(outcome.named(task), wanted)

    def test_a_request_that_is_already_creating_files_needs_no_verb(self):
        task = "Quiero una agenda, la lógica en agenda.py y los datos en datos.py"
        self.assertEqual(outcome.named(task), [])
        self.assertEqual(outcome.named(task, creating=True), ["agenda.py", "datos.py"])
        task = "The report should be like old.py and read data.json"
        self.assertEqual(outcome.named(task, creating=True), [])

    def test_a_file_that_exists_is_not_missing(self):
        self.assertEqual(outcome.named("create a.py and b.py", {"a.py": ""}), ["b.py"])
        self.assertEqual(outcome.lacking(["a.py", "b.py"], {"app/a.py": ""}), ["b.py"])
        for tree, missing in (
            (["app/a.py", "app/b.py"], []),
            (["a.py", "b.py"], []),
            (["a.py", "app/b.py"], ["b.py"]),
            (["x/a.py", "y/b.py"], ["a.py", "b.py"]),
        ):
            self.assertEqual(outcome.lacking(["a.py", "b.py"], tree), missing, tree)

    def test_a_name_with_its_folder(self):
        for text in ("Create main.py and ./sub/lib.py", "crea main.py y sub/lib.py"):
            self.assertEqual(outcome.named(text), ["main.py", "sub/lib.py"])
        self.assertEqual(outcome.named("create ../out.py and /etc/x.py"), [])


class Claims(unittest.TestCase):
    def test_a_reply_that_says_it_was_done(self):
        for reply in (
            "He modificado el archivo index.html.",
            "El archivo a.py ha sido eliminado.",
            "Eliminé el archivo.",
            "Se han creado los archivos.",
            "I've created the file.",
            "The bug has been fixed.",
            "I ran the tests successfully.",
        ):
            with self.subTest(reply=reply):
                self.assertTrue(outcome.claims(reply))

    def test_plans_and_denials_are_not_claims(self):
        for reply in (
            "No he modificado nada.",
            "I have not changed anything.",
            "It was not deleted.",
            "Propongo cambiar el color.",
            "You can run it with python.",
            "Puedo crear archivos cuando me lo pidas.",
            "La función suma los precios.",
        ):
            with self.subTest(reply=reply):
                self.assertFalse(outcome.claims(reply))


class Tests(unittest.TestCase):
    def test_asking_for_new_tests(self):
        for task in (
            "Escribe pruebas para tienda.py",
            "crea unas pruebas unitarias",
            "agrega tests para la función total",
            "Crea calculadora.py con pruebas",
            "add tests",
            "write unit tests for shop.py",
            "Create a parser with tests",
            "add a test for discount",
        ):
            with self.subTest(task=task):
                self.assertTrue(outcome.wants_tests(task))

    def test_other_requests_about_tests(self):
        for task in (
            "haz que las pruebas pasen",
            "make the tests pass",
            "fix the failing test",
            "arregla el código, no toques las pruebas",
            "crea a.py sin pruebas",
            "create a.py without tests",
            "do not write tests",
            "corre las pruebas",
            "crea una página de contacto",
        ):
            with self.subTest(task=task):
                self.assertFalse(outcome.wants_tests(task))


class Lines(unittest.TestCase):
    def test_each_state_is_said_in_plain_words(self):
        def said(**facts):
            return "\n".join(outcome.Outcome("", **facts).lines())

        self.assertIn("Not written yet · a.py", said(waiting=["a.py"]))
        self.assertEqual(said(waiting=["a.py"], told=True), "")
        self.assertIn(
            "1 file written and read back · not tested", said(written={"a": ""})
        )
        self.assertIn("checks passed", said(written={"a": ""}, tests=True))
        self.assertIn("checks failed", said(written={"a": ""}, tests=False))
        self.assertIn("you asked for b.py", said(written={"a": ""}, missing=["b.py"]))
        self.assertIn("Not as written on disk · a.py", said(changed_since=["a.py"]))
        self.assertEqual(said(), "")


if __name__ == "__main__":
    unittest.main()
