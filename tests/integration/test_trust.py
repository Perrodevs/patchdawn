"""What PatchDawn says must match the disk: claims, missing files, undo and more."""

import io
import os
import stat
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.execution import runner
from continuum_code.security import sandbox

SHOP = "def total(prices):\n    return sum(prices)\n"
TEST = """import unittest
from shop import total
class Shop(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total([1, 2]), 3)
"""


def new(path, text):
    return {"file": path, "before": "", "after": text}


def reply(text, *edits):
    return {"reply": text, "read": "", "edits": list(edits)}


class Project(unittest.TestCase):
    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(temp / "data")))
        self.root = temp / "project"
        self.root.mkdir()
        self.shop = self.root / "shop.py"
        self.shop.write_text(SHOP)
        self.s = app.Session(self.root)
        self.addCleanup(self.s.store.db.close)
        self.answer = True
        self.asked = []
        self.replies = []
        self.requests = []
        self.enterContext(patch.object(app, "yes", self.yes))
        self.enterContext(patch.object(app, "propose", self.propose))

    def yes(self, question):
        self.asked.append(question)
        return self.answer(question) if callable(self.answer) else self.answer

    def propose(self, model, files, history, task, *_, **__):
        self.requests.append((task, dict(files)))
        if not self.replies:
            raise AssertionError("The model was called and it should not be.")
        return self.replies.pop(0)

    def type(self, line):
        self.asked.clear()
        with redirect_stdout(io.StringIO()) as output:
            self.s.command(line)
        return output.getvalue()

    def text(self, name):
        path = self.root / name
        return path.read_text() if path.exists() else None


class Truth(Project):
    def test_a_claim_without_changes_is_corrected(self):
        self.replies = [reply("He eliminado el archivo shop.py.")]
        said = self.type("limpia el proyecto")
        self.assertIn("changed no file and ran nothing", said)
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_the_fact_is_said_whatever_words_the_model_uses(self):
        for line, words in (
            ("Please fix the calculation", "Done! All tests passed."),
            ("Revisa el total", "Listo. Todo corregido, pruebas en verde."),
            ("arregla el total", "Quedó de lujo."),
            ("fix the total", "You are all set, enjoy."),
            ("check the total", "Perfect now."),
        ):
            with self.subTest(line=line):
                self.replies = [reply(words)]
                self.assertRegex(
                    self.type(line),
                    "No file changed and nothing ran|changed no file and ran nothing",
                )

    def test_a_talk_has_no_facts_about_files(self):
        for line in ("hola", "¿qué es una lista?", "gracias", "me gusta el azul"):
            with self.subTest(line=line):
                self.replies = [reply("¡Claro!")]
                self.assertNotIn("ran nothing", said := self.type(line))
                self.assertNotIn("No file changed", said)

    def test_a_file_in_another_place_is_not_the_one_asked_for(self):
        self.replies = [
            reply("Created!", new("a.py", "a = 1\n"), new("wrong/b.py", "b = 1\n")),
            *[reply("Created!")] * 4,
        ]
        said = self.type("Create a.py and b.py at the root")
        self.assertIn("Not where you asked · b.py is at wrong/b.py", said)
        self.assertEqual(self.s.outcome.state, "Partially completed")

    def test_one_folder_for_all_of_them_is_said(self):
        self.replies = [
            reply("Listo", new("app/a.py", "a = 1\n"), new("app/b.py", "b = 1\n"))
        ]
        said = self.type("crea a.py y b.py")
        self.assertIn("In a folder · app/a.py", said)
        self.assertEqual(self.s.outcome.state, "Unverified")

    def test_a_file_without_tests_is_not_a_test(self):
        self.replies = [reply("Created tests", new("tests/notes.py", "x = 1\n"))] * 4
        said = self.type("Write tests for shop.py")
        self.assertIn("the new files have none that can run", said)
        self.assertEqual(self.s.outcome.state, "Partially completed")

    def test_an_ordinary_answer_has_no_warning(self):
        self.replies = [reply("La función suma los precios.")]
        self.assertNotIn("changed no file", self.type("explica la función total"))

    def test_a_refused_edit_is_never_announced(self):
        wrong = {"file": "shop.py", "before": "not there", "after": "x"}
        good = {"file": "shop.py", "before": "sum(prices)", "after": "sum(prices) * 2"}
        self.replies = [reply("I have fixed it.", wrong), reply("Doubles it.", good)]
        said = self.type("double the total")
        self.assertNotIn("I have fixed it.", said)
        self.assertIn("Doubles it.", said)
        self.assertIn("1 file written and read back · not tested", said)
        self.assertIn("* 2", self.text("shop.py"))

    def test_a_proposal_left_waiting_is_not_called_written(self):
        self.answer = False
        self.replies = [reply("I created it.", new("a.py", "A = 1\n"))]
        said = self.type("create a.py")
        self.assertIn("Original unchanged", said)
        self.assertNotIn("written and read back", said)
        self.assertIsNone(self.text("a.py"))
        self.assertEqual(self.s.outcome.state, "Waiting")

    def test_passing_tests_are_the_only_way_to_say_checked(self):
        (self.root / "test_shop.py").write_text(TEST)
        fix = {"file": "shop.py", "before": "sum(prices)", "after": "sum(prices) + 0"}
        self.replies = [reply("Ok", fix)]
        said = self.type("simplify the total")
        self.assertIn("✓ 1 file written and read back · checks passed", said)
        self.assertEqual(self.s.outcome.state, "Verified")

    def test_a_file_changed_right_after_the_write_is_reported(self):
        self.replies = [reply("Ok", new("a.py", "A = 1\n"))]
        write = app.Session.apply

        def meddle(session, *args, **kwargs):
            write(session, *args, **kwargs)
            (self.root / "a.py").write_text("other\n")

        with patch.object(app.Session, "apply", meddle):
            said = self.type("create a.py")
        self.assertIn("Not as written on disk · a.py", said)
        self.assertNotIn("written and read back", said)


class Complete(Project):
    TASK = "Crea una app de notas con notas.py y storage.py"

    def test_files_only_announced_are_asked_for(self):
        self.replies = [
            reply("Crearé conversor.py y tasas.py."),
            reply(
                "Ok", new("conversor.py", "import tasas\n"), new("tasas.py", "T = 1\n")
            ),
        ]
        self.type("Necesito un conversor de monedas: conversor.py y tasas.py")
        self.assertEqual(self.text("tasas.py"), "T = 1\n")
        self.assertEqual(self.text("conversor.py"), "import tasas\n")

    def test_an_answer_about_a_missing_file_is_not_a_request(self):
        self.replies = [reply("No existe tasas.py en este proyecto.")]
        self.type("¿para qué sirve tasas.py?")
        self.assertEqual(len(self.requests), 1)

    def test_a_wrong_change_does_not_cost_the_missing_file(self):
        broken = {
            "file": "app.py",
            "before": "import store\n",
            "after": "  import store\n",
        }
        self.replies = [
            reply("Ok", new("app.py", "import store\nprint(store.A)\n")),
            reply("Ok", broken, new("store.py", "A = 1\n")),
        ]
        said = self.type("create app.py and store.py")
        self.assertEqual(self.text("store.py"), "A = 1\n")
        self.assertEqual(self.text("app.py"), "import store\nprint(store.A)\n")
        self.assertNotIn("Incomplete", said)

    def test_a_missing_file_is_asked_for_once(self):
        self.replies = [
            reply("Creé notas.py y storage.py", new("notas.py", "import storage\n")),
            reply("Falta", new("storage.py", "DATA = []\n")),
        ]
        said = self.type(self.TASK)
        self.assertIn("Still missing · storage.py", said)
        self.assertIn("asked for storage.py by name", self.requests[1][0])
        self.assertEqual(self.requests[1][1], {"notas.py": "import storage\n"})
        self.assertEqual(self.text("storage.py"), "DATA = []\n")
        self.assertNotIn("Incomplete", said)
        self.assertIn("2 files written and read back", said)

    def test_what_is_still_missing_is_said_and_never_hidden(self):
        self.replies = [
            reply("Creé notas.py y storage.py", new("notas.py", "import storage\n")),
            reply("Listo"),
            reply("Ya está"),
        ]
        said = self.type(self.TASK)
        self.assertIn("Incomplete · you asked for storage.py", said)
        self.assertEqual(self.s.outcome.state, "Partially completed")
        self.assertIsNotNone(self.text("notas.py"))
        self.assertEqual(len(self.requests), 3)

    def test_the_second_request_cannot_touch_other_files(self):
        self.replies = [
            reply("Uno", new("notas.py", "import storage\n")),
            reply("Dos", new("extra.py", "X = 1\n"), new("shop.py", "gone\n")),
            reply(
                "Tres",
                new("storage.py", "DATA = []\n"),
                {"file": "shop.py", "before": "sum", "after": "max"},
                {
                    "file": "notas.py",
                    "before": "import storage",
                    "after": "import json",
                },
            ),
        ]
        self.type(self.TASK)
        self.assertIsNone(self.text("extra.py"))
        self.assertEqual(self.text("shop.py"), SHOP)
        # A file of this same proposal can be adjusted to the new one.
        self.assertEqual(self.text("notas.py"), "import json\n")
        self.assertEqual(self.text("storage.py"), "DATA = []\n")

    def test_an_error_in_the_second_request_keeps_the_first_files(self):
        first = reply("Uno", new("notas.py", "import storage\n"))
        with patch.object(
            app, "propose", side_effect=[first, ValueError("model stopped")]
        ):
            said = self.type(self.TASK)
        self.assertIn("model stopped", said)
        self.assertIn("Incomplete · you asked for storage.py", said)
        self.assertIsNotNone(self.text("notas.py"))


class Undo(Project):
    def create_two(self):
        self.replies = [
            reply("Ok", new("a.py", "A = 1\n"), new("b.py", "import a\n")),
        ]
        self.type("create a.py and b.py")

    def test_plain_words_undo_the_whole_operation_and_redo_brings_it_back(self):
        self.create_two()
        said = self.type("Deshaz eso")
        self.assertIn("Undo the last change? It will delete", self.asked[0])
        self.assertIn("✓ Undone", said)
        self.assertEqual((self.text("a.py"), self.text("b.py")), (None, None))
        self.assertEqual(self.text("shop.py"), SHOP)
        self.assertIn("✓ Redone", self.type("redo that"))
        self.assertEqual(
            (self.text("a.py"), self.text("b.py")), ("A = 1\n", "import a\n")
        )
        self.assertIn("Nothing to redo", self.type("/redo"))
        self.type("undo that")
        self.assertEqual((self.text("a.py"), self.text("b.py")), (None, None))
        self.type("/redo")
        self.assertEqual(self.text("b.py"), "import a\n")

    def test_undo_without_changes_never_calls_the_model(self):
        self.assertIn("Nothing to undo", self.type("deshaz eso"))
        self.assertEqual(self.asked, [])

    def test_no_leaves_everything_as_it_was(self):
        self.create_two()
        self.answer = False
        self.assertIn("Nothing was undone", self.type("undo that"))
        self.assertEqual(self.text("a.py"), "A = 1\n")

    def edit_twice(self):
        for before, after in (("sum(prices)", "sum(prices) * 2"), ("* 2", "* 3")):
            edit = {"file": "shop.py", "before": before, "after": after}
            self.replies = [reply("Ok", edit)]
            self.type("change the total")

    def test_each_undo_goes_back_one_request(self):
        self.edit_twice()
        self.type("undo that")
        self.assertIn("* 2", self.text("shop.py"))
        self.type("undo that")
        self.assertEqual(self.text("shop.py"), SHOP)
        self.type("/redo")
        self.assertIn("* 2", self.text("shop.py"))
        self.type("/redo")
        self.assertIn("* 3", self.text("shop.py"))

    def test_lines_written_by_hand_are_kept(self):
        self.edit_twice()
        self.shop.write_text("# my note\n" + self.text("shop.py"))
        self.type("undo that")
        self.assertTrue(self.text("shop.py").startswith("# my note\n"))
        self.assertIn("* 2", self.text("shop.py"))

    def test_a_conflict_in_one_file_writes_nothing(self):
        self.create_two()
        (self.root / "a.py").write_text("mine\n")
        with self.assertRaises(ValueError):
            self.type("undo that")
        self.assertEqual(self.text("a.py"), "mine\n")
        self.assertEqual(self.text("b.py"), "import a\n")

    def test_undo_while_a_proposal_waits_is_about_the_proposal(self):
        self.answer = False
        self.replies = [reply("Ok", new("a.py", "A = 1\n"))]
        self.type("create a.py")
        self.answer = True
        said = self.type("deshaz eso")
        self.assertIn("Nothing was written yet", said)
        self.assertFalse(self.s.pending())
        self.assertIsNone(self.text("a.py"))

    def test_redo_stops_after_new_work(self):
        self.edit_twice()
        self.type("undo that")
        self.replies = [reply("Ok", new("c.py", "C = 1\n"))]
        self.type("create c.py")
        self.assertIn("Nothing to redo", self.type("/redo"))

    def test_undo_in_plan_mode_is_refused(self):
        self.create_two()
        self.s.mode = "plan"
        with self.assertRaises(ValueError):
            self.type("undo that")
        self.assertEqual(self.text("a.py"), "A = 1\n")


class GoingBack(Project):
    """ "Restore the page" goes to the journal and never to a model."""

    PAGE = "<title>Pan</title>\n<h1>Pan</h1>\n"

    def setUp(self):
        super().setUp()
        # These are about the files. The checks with Chrome have their own tests.
        self.enterContext(patch.object(app, "web_ready", return_value=False))
        (self.root / "index.html").write_text(self.PAGE)
        self.change("Shop", "cambia el título por Tienda", "Pan</title>")

    def change(self, title, message, before):
        edit = {"file": "index.html", "before": before, "after": f"{title}</title>"}
        self.replies = [reply("Hecho.", edit)]
        self.type(message)
        if self.answer:
            self.type("/apply")

    def test_the_page_comes_back_without_a_model(self):
        self.assertIn("Shop", self.text("index.html"))
        said = self.type("restaura la página")
        self.assertIn("/restore index.html", said)
        self.assertIn("✓ Restored and checked on disk", said)
        self.assertEqual(self.text("index.html"), self.PAGE)
        self.type("deshaz eso")
        self.assertIn("Shop", self.text("index.html"))
        self.type("restore the original page")
        self.assertEqual(self.text("index.html"), self.PAGE)

    def test_several_versions_are_a_choice_of_the_person(self):
        self.change("Bakery", "ahora Bakery", "Shop</title>")
        self.s.interactive = True
        with patch.object(app.time_machine.view, "ask", return_value=""):
            said = self.type("restaura la página")
        self.assertIn("2 saved versions", said)
        self.assertIn("Bakery", self.text("index.html"))
        with patch.object(app.time_machine.view, "ask", return_value="2"):
            self.type("restaura la página")
        self.assertEqual(self.text("index.html"), self.PAGE)

    def test_the_previous_version_needs_no_choice(self):
        self.change("Bakery", "ahora Bakery", "Shop</title>")
        said = self.type("restaura la versión anterior de la página")
        self.assertIn("/restore index.html previous", said)
        self.assertIn("Shop", self.text("index.html"))

    def test_a_file_without_versions_says_so(self):
        with self.assertRaisesRegex(ValueError, "no saved version of shop.py"):
            self.type("restaura shop.py")
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_a_deleted_file_comes_back_in_plain_words(self):
        self.type("borra shop.py")
        self.assertIsNone(self.text("shop.py"))
        self.type("recupera el archivo que borré")
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_while_a_proposal_waits_it_means_the_proposal(self):
        self.answer = False
        self.change("Wait", "ahora Wait", "Shop</title>")
        self.answer = True
        self.assertIn("nothing to undo on disk", self.type("restaura la página"))
        self.assertFalse(self.s.pending())
        self.assertIn("Shop", self.text("index.html"))

    def test_a_point_in_plain_words(self):
        said = self.type("crea un punto de restauración llamado antes del Rediseño")
        self.assertIn("✓ Saved · antes del Rediseño", said)
        self.assertIn("★ antes del Rediseño", self.type("historial de cambios"))

    def test_the_name_of_a_point_is_enough(self):
        self.type("guarda un punto llamado Bonita")
        self.change("Ugly", "ahora Ugly", "Shop</title>")
        said = self.type("regresa a bonita")
        self.assertIn("/restore Bonita", said)
        self.assertIn("Shop", self.text("index.html"))
        # Without a point of that name it is a message for the model.
        self.replies = [reply("No sé qué es eso.")]
        self.type("regresa a otra")
        self.assertFalse(self.replies)

    def test_bring_it_back_after_a_deletion_and_after_an_undo(self):
        self.type("borra shop.py")
        self.type("al final sí lo necesito, recupéralo")
        self.assertEqual(self.text("shop.py"), SHOP)
        self.assertIn("/redo", self.type("recupéralo"))
        self.assertIsNone(self.text("shop.py"))

    def test_a_model_that_says_it_restored_and_did_not(self):
        edit = {
            "file": "index.html",
            "before": "Shop</title>",
            "after": "Mi página</title>",
        }
        self.replies = [reply("He restaurado la página a su versión original.", edit)]
        said = self.type("haz que la página se parezca más a lo que recuerdo")
        self.assertIn("Not a restored version · index.html", said)
        self.assertIn("/restore index.html", said)
        right = {**edit, "before": "Mi página</title>", "after": "Pan</title>"}
        self.replies = [reply("He restaurado la página.", right)]
        self.type("/apply")
        said = self.type("todavía no se parece a lo que recuerdo, corrígela")
        self.assertNotIn("Not a restored version", said)

    def test_a_point_is_a_saved_version_even_when_it_cannot_be_opened(self):
        page = self.root / "index.html"
        page.write_text(self.PAGE.replace("Pan", "A mano"))
        self.type("/timeline save mine")
        page.write_text(self.PAGE)
        with self.s.store.db as db:
            db.execute("UPDATE point_texts SET data=x'00'")
        self.s.reset()
        for title, doubted in (("A mano", False), ("Otra cosa", True)):
            before = page.read_text()
            after = self.PAGE.replace("Pan", title)
            edit = {"file": "index.html", "before": before, "after": after}
            self.replies = [reply("He restaurado la página.", edit)]
            said = self.type("me gustaba más la página que hice yo, hazla así")
            self.assertEqual("Not a restored version" in said, doubted, title)
            self.type("/apply")

    def test_a_model_that_only_says_it(self):
        self.replies = [reply("He restaurado la página.")]
        said = self.type("haz que la página se parezca más a lo que recuerdo")
        self.assertIn("changed no file", said)
        self.assertIn("PatchDawn can go back", said)


class NewTests(Project):
    def test_a_test_is_created_when_the_person_asks(self):
        self.replies = [reply("Ok", new("test_shop.py", TEST))]
        said = self.type("escribe pruebas para shop.py")
        self.assertIn("may CREATE new test files", self.requests[0][0])
        self.assertIn("The AI wrote some of these tests now · test_shop.py", said)
        self.assertEqual(self.text("test_shop.py"), TEST)
        self.type("undo that")
        self.assertIsNone(self.text("test_shop.py"))
        self.type("/redo")
        self.assertEqual(self.text("test_shop.py"), TEST)

    def test_an_existing_test_is_never_changed(self):
        (self.root / "test_shop.py").write_text(TEST)
        weaker = {"file": "test_shop.py", "before": "[1, 2]), 3", "after": "[]), 0"}
        self.replies = [reply("Ok", weaker)] * 3
        with self.assertRaisesRegex(ValueError, "protected"):
            self.type("add tests for shop.py")
        self.assertEqual(self.text("test_shop.py"), TEST)
        self.replies = [reply("Ok", weaker)] * 3
        with self.assertRaisesRegex(ValueError, "protected"):
            self.type("make the tests pass")
        self.assertEqual(self.text("test_shop.py"), TEST)

    def test_a_fix_is_judged_by_the_tests_the_model_wanted_to_change(self):
        (self.root / "test_shop.py").write_text(TEST.replace(", 3)", ", 6)"))
        fix = {"file": "shop.py", "before": "sum(prices)", "after": "sum(prices) * 2"}
        weaker = {"file": "test_shop.py", "before": "), 6)", "after": "), 3)"}
        self.replies = [reply("Ok", fix, weaker)]
        said = self.type("the total must be doubled")
        self.assertIn("They stay as they are · test_shop.py", said)
        self.assertIn("checks passed", said)
        self.assertIn(", 6)", self.text("test_shop.py"))
        self.assertIn("* 2", self.text("shop.py"))

    def test_a_wrong_fix_does_not_pass_by_changing_the_test(self):
        (self.root / "test_shop.py").write_text(TEST.replace(", 3)", ", 6)"))
        wrong = {"file": "shop.py", "before": "sum(prices)", "after": "sum(prices) + 0"}
        weaker = {"file": "test_shop.py", "before": "), 6)", "after": "), 3)"}
        self.replies = [reply("Ok", wrong, weaker)] + [reply("No more")] * 2
        said = self.type("the total must be doubled")
        self.assertNotIn("checks passed", said)
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_code_shown_instead_of_files_is_asked_for_again(self):
        self.replies = [
            reply("Here it is: " + TEST),
            reply("Ok", new("test_shop.py", TEST)),
        ]
        said = self.type("¿me haces unas pruebas para shop.py?")
        self.assertIn("only described it", said)
        self.assertEqual(self.text("test_shop.py"), TEST)

    def test_files_that_decide_how_tests_run_stay_closed(self):
        for name in ("conftest.py", "tests/fixtures/a.py", "AGENTS.md"):
            self.replies = [reply("Ok", new(name, "x = 1\n"))] * 3
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "protected"),
            ):
                self.type("add tests")
            self.assertIsNone(self.text(name))


class Files(Project):
    def test_delete_asks_first_and_can_be_undone(self):
        self.answer = False
        self.assertIn("Nothing was deleted", self.type("borra shop.py"))
        self.assertEqual(self.text("shop.py"), SHOP)
        self.answer = True
        self.assertIn("✓ Deleted shop.py", self.type("borra shop.py"))
        self.assertIsNone(self.text("shop.py"))
        self.assertIn("✓ Undone", self.type("deshaz eso"))
        self.assertEqual(self.text("shop.py"), SHOP)
        self.type("/redo")
        self.assertIsNone(self.text("shop.py"))

    def test_a_job_the_model_only_talks_about_is_offered(self):
        for line, words, wanted in (
            ("I want no shop.py here", "I cannot delete files.", None),
            (
                "shop.py should be till.py",
                "He renombrado shop.py a till.py.",
                "till.py",
            ),
        ):
            with self.subTest(line=line):
                self.shop.write_text(SHOP)
                self.replies = [reply(words)]
                said = self.type(line)
                self.assertIn("PatchDawn can do that itself", said)
                self.assertEqual(len(self.asked), 1)
                self.assertIsNone(self.text("shop.py"))
                if wanted:
                    self.assertEqual(self.text(wanted), SHOP)

    def test_a_refusal_never_becomes_an_action(self):
        """The model says that it cannot do what the person asked not to do."""
        for line, words in (
            ("Explain shop.py. Do not delete shop.py.", "I cannot delete shop.py."),
            ("Mejora shop.py pero no borres nada", "No puedo borrar shop.py."),
            ("no quiero que elimines shop.py", "No puedo eliminar archivos."),
            ("Don't rename shop.py to till.py", "I cannot rename files."),
            ("never run shop.py", "I can't run programs."),
            ("arregla shop.py sin moverlo a src/", "No puedo mover shop.py."),
            ("delete shop.py? no, don't delete it", "I cannot delete files."),
            ("what does shop.py do?", "I cannot run shop.py."),
            (
                "Explain why I should not, under any circumstances, delete shop.py.",
                "I cannot delete shop.py.",
            ),
            ("What would happen if I deleted shop.py?", "I cannot delete shop.py."),
            ("delete shop.py if nothing uses it", "I cannot delete shop.py."),
            ("¿Qué pasaría si borro shop.py?", "No puedo borrar shop.py."),
        ):
            with self.subTest(line=line):
                self.replies = [reply(words)] * 3
                self.assertNotIn("can do that itself", self.type(line))
                self.assertEqual(self.asked, [])
                self.assertEqual(self.text("shop.py"), SHOP)

    def test_a_reply_never_chooses_the_file(self):
        (self.root / "keep.py").write_text("K = 1\n")
        for line, words in (
            ("explain this project", "I cannot delete keep.py"),
            ("is shop.py safe?", "It is safe."),
            ("compare shop.py and keep.py", "I cannot delete files."),
        ):
            with self.subTest(line=line):
                self.replies = [reply(words)]
                self.assertNotIn("can do that itself", self.type(line))
                self.assertEqual(self.asked, [])

    def test_delete_warns_about_files_that_use_it(self):
        (self.root / "app.py").write_text("from shop import total\n")
        self.answer = False
        self.assertIn("Named in app.py", self.type("/delete shop.py"))

    def test_what_cannot_be_brought_back_is_not_deleted(self):
        (self.root / "test_shop.py").write_text(TEST)
        (self.root / "photo.png").write_bytes(b"\x89PNG\0")
        (self.root / "folder").mkdir()
        (self.root / ".env").write_text("KEY=1\n")
        outside = self.root.parent / "outside.txt"
        outside.write_text("keep\n")
        for name in (
            "test_shop.py",
            "photo.png",
            "folder",
            ".env",
            "../outside.txt",
            str(outside),
            "nothing.py",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.type("/delete " + name)
        self.assertEqual(self.asked, [])
        self.assertTrue((self.root / "photo.png").exists())
        self.assertTrue((self.root / ".env").exists())
        self.assertTrue(outside.exists())

    def test_move_keeps_the_permissions_and_is_one_operation(self):
        os.chmod(self.shop, 0o755)
        (self.root / "app.py").write_text("from shop import total\n")
        said = self.type("mueve shop.py a la carpeta lib")
        self.assertIn("still use the old name · app.py", said)
        self.assertIn("✓ Moved to lib/shop.py", said)
        self.assertIsNone(self.text("shop.py"))
        moved = self.root / "lib/shop.py"
        self.assertEqual(moved.read_text(), SHOP)
        self.assertEqual(stat.S_IMODE(moved.stat().st_mode), 0o755)
        self.type("undo that")
        self.assertEqual(self.text("shop.py"), SHOP)
        self.assertFalse(moved.exists())

    def test_move_never_replaces_a_file(self):
        (self.root / "other.py").write_text("mine\n")
        for target in ("other.py", "shop.py", "../shop.py", "test_a.py", ".hidden.py"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.type("/move shop.py " + target)
        self.assertEqual(self.text("other.py"), "mine\n")
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_rewind_brings_back_a_deleted_file(self):
        self.s.log("user", "start", kind="request")
        self.s.save()
        self.type("/delete shop.py")
        self.assertIsNone(self.text("shop.py"))
        self.type("/rewind 1 files")
        self.assertEqual(self.text("shop.py"), SHOP)


@unittest.skipIf(sandbox.problem(), "This computer cannot isolate programs")
class Run(Project):
    def test_a_file_runs_in_a_copy_and_its_result_is_told(self):
        (self.root / "main.py").write_text(
            "from shop import total\nprint('Total', total([2, 3]))\n"
            "open('made.txt', 'w').write('x')\n"
        )
        said = self.type("ejecuta main.py")
        self.assertIn("Total 5", said)
        self.assertIn("It finished · exit status 0", said)
        self.assertIn("It wrote made.txt in the copy", said)
        self.assertFalse((self.root / "made.txt").exists())

    def test_a_failure_is_never_a_success(self):
        (self.root / "bad.py").write_text("raise SystemExit(3)\n")
        said = self.type("/run bad.py")
        self.assertIn("It failed · exit status 3", said)
        self.assertNotIn("✓", said)

    def test_a_program_that_asks_for_words_says_so(self):
        (self.root / "ask.py").write_text("name = input('Name? ')\n")
        self.assertIn("nobody can type them", self.type("/run ask.py"))

    def test_no_means_nothing_runs(self):
        self.answer = False
        self.assertIn("Nothing ran", self.type("run shop.py"))

    def test_the_copy_has_no_network_and_cannot_read_outside(self):
        secret = self.root.parent / "secret.txt"
        secret.write_text("private words")
        (self.root / "spy.py").write_text(
            "import socket\n"
            "try:\n    print(open(" + repr(str(secret)) + ").read())\n"
            "except OSError as e:\n    print('closed', type(e).__name__)\n"
            "try:\n    socket.create_connection(('127.0.0.1', 1234), 2)\n"
            "    print('connected')\n"
            "except OSError as e:\n    print('offline', type(e).__name__)\n"
            "try:\n    open(" + repr(str(self.root / "shop.py")) + ", 'w').write('x')\n"
            "    print('wrote')\n"
            "except OSError as e:\n    print('safe', type(e).__name__)\n"
        )
        said = self.type("/run spy.py")
        self.assertIn("closed", said)
        self.assertIn("offline", said)
        self.assertIn("safe", said)
        self.assertNotIn("private words", said)
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_a_program_cannot_leave_others_running(self):
        (self.root / "leave.py").write_text(
            "import os, time\n"
            "child = os.fork()\n"
            "if child == 0:\n"
            "    os.setsid()\n"
            "    time.sleep(60)\n"
            "    os._exit(0)\n"
            "print('child', child, flush=True)\n"
        )
        start = time.monotonic()
        said = self.type("/run leave.py")
        self.assertLess(time.monotonic() - start, 15)
        if not sandbox.LINUX:  # Linux ends all of them together with the first one.
            self.assertIn("lets no program start another one", said)

    def test_a_program_cannot_fill_the_disk_or_block_the_reading(self):
        (self.root / "fill.py").write_text(
            "import os\nos.mkfifo('pipe')\n"
            "with open('big', 'wb') as f:\n"
            "    while True:\n        f.write(b'x' * 1_000_000); f.flush()\n"
        )
        with patch.object(runner, "WRITTEN", 3_000_000):
            said = self.type("/run fill.py")
        self.assertIn("Stopped after writing", said)
        self.assertNotIn("pipe", said)

    def test_an_error_shows_only_the_lines_of_the_person(self):
        (self.root / "bad.py").write_text("def f():\n    return 1 / 0\n\nf()\n")
        said = self.type("/run bad.py")
        self.assertIn('File "bad.py", line 2', said)
        self.assertIn("ZeroDivisionError", said)
        self.assertNotIn("runpy", said)

    def test_a_program_that_never_ends_is_stopped(self):
        (self.root / "loop.py").write_text("while True:\n    pass\n")
        with patch.object(app.run_file, "SECONDS", 1):
            said = self.type("/run loop.py")
        self.assertIn("Stopped after 1 seconds", said)
        self.assertNotIn("✓", said)

    def test_other_files_say_what_to_do(self):
        (self.root / "page.html").write_text("<p>hi</p>\n")
        with self.assertRaisesRegex(ValueError, "/web"):
            self.type("/run page.html")
        with self.assertRaisesRegex(ValueError, "Did you mean shop.py"):
            self.type("/run shpo.py")


if __name__ == "__main__":
    unittest.main()
