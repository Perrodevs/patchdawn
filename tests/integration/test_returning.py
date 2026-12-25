"""Messages that sound like going back get an offer. The person or the disk decides."""

import unittest
from unittest.mock import patch

from continuum_code.core import app, outcome, returning
from continuum_code.memory import timeline
from tests.integration.test_trust import SHOP, Project, reply

PAGE = "<title>Pan</title>\n<h1>Pan</h1>\n"
OTHER = "/restore index.html"

# What each message offers when index.html has one earlier version.
OFFERS = {
    OTHER: """
        me quedo con la versión vieja; me gustaba más la versión vieja; quiero la de antes
        prefiero la página vieja; ponme la página como estaba; la página de antes era mejor
        I liked the old version; use the old page; I want the page back
        give me my page back; I want index.html back; quiero index.html de vuelta
        me gustaba más como estaba antes; I want it the way it was
        déjame la página que tenía; put the page back; bring it back""",
    OTHER + " previous": """
        ponme la página igual que antes de pedirte esto; quiero la versión anterior
        dame la página anterior; use the previous version; quiero la versión previa
        I want it like it was before you changed it""",
    "/restore 0 index.html": """
        prefiero la versión original; quiero el archivo original; use the first version
        quiero la página original""",
}
# Questions, new work, parts, other things and the word no belong to the model.
MODEL = """
    ¿cómo estaba antes el título?; cómo restauro un commit; how do I restore a file
    qué versión anterior tenía; what was the old version; cuál era la página original
    no restaures la página; do not restore the page; ya no quiero la versión vieja
    don't bring it back; I don't want the old version
    restaura la página y hazla verde; quiero la página vieja pero con otro título
    I want the old page but keep the footer; restore only the title of the page
    pon el color anterior; quiero el título original; use the old color
    agrega un botón que diga Volver a la versión anterior; add a restore button
    pon un párrafo que diga: quiero la versión vieja; escribe "la versión original"
    crea una función que restaure la página; add a link back to the page
    implement undo for the editor; recuperar contraseña; quiero recuperar mi cuenta
    vuelve al chat anterior; usa el modelo anterior; quiero el tema original
    quiero la versión anterior de python; vuelve a intentarlo; vuelve a hacerlo
    if it fails restore the page; cuando termines restaura la página
    haz una página como la de antes para otro negocio con menú; compara con la versión anterior
    muéstrame la versión anterior; show me the old page; explica la versión original
    usa la función anterior; quiero la clase original; me gusta la página
    the user goes back to the page; quiero una página de recetas
    restaura la página de login que borramos; I want the login page back
    quiero que la página principal se vea como antes
"""


def lines(text):
    return [
        " ".join(x.split()) for x in text.replace("\n", ";").split(";") if x.strip()
    ]


class Base(Project):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(app, "web_ready", return_value=False))
        self.page = self.root / "index.html"
        self.page.write_text(PAGE)
        self.change("Shop")

    def change(self, title, message="cambia el título", name="index.html"):
        before = self.text(name)
        after = before.replace(before.splitlines()[0], f"<title>{title}</title>")
        edit = {"file": name, "before": before, "after": after}
        self.replies = [reply("Hecho.", edit)]
        self.type(message)
        self.type("/apply")
        self.assertIn(title, self.text(name))


class Offer(Base):
    def test_what_each_message_offers(self):
        self.s.reset()
        for command, text in OFFERS.items():
            for line in lines(text):
                with self.subTest(line):
                    self.assertEqual(
                        returning.maybe(self.s, line)
                        or app.intents.command(self.s, line),
                        command,
                    )

    def test_the_rest_belongs_to_the_model(self):
        self.s.reset()
        for line in lines(MODEL):
            with self.subTest(line):
                self.assertIsNone(returning.maybe(self.s, line))

    def test_without_history_nothing_is_offered(self):
        fresh = self.root.parent / "other"
        fresh.mkdir()
        (fresh / "index.html").write_text(PAGE)
        session = app.Session(fresh)
        self.addCleanup(session.store.db.close)
        for text in OFFERS.values():
            for line in lines(text):
                self.assertIsNone(returning.maybe(session, line), line)

    def test_yes_goes_back_without_a_model(self):
        said = self.type("me quedo con la versión vieja")
        self.assertIn("This sounds like going back · /restore index.html", said)
        self.assertIn("✓ Restored and checked on disk", said)
        self.assertEqual(self.text("index.html"), PAGE)

    def test_no_sends_the_message_to_the_model(self):
        self.answer = False
        self.replies = [reply("Entendido.")]
        said = self.type("me quedo con la versión vieja")
        self.assertIn("The AI reads your message now.", said)
        self.assertEqual(self.replies, [])
        self.assertIn("Shop", self.text("index.html"))

    def test_with_several_versions_the_person_chooses(self):
        self.change("Bakery")
        self.s.interactive = True
        with patch.object(app.time_machine.view, "ask", return_value="2"):
            said = self.type("me quedo con la versión vieja")
        self.assertIn("2 saved versions", said)
        self.assertEqual(self.text("index.html"), PAGE)

    def test_a_waiting_proposal_is_what_gets_rejected(self):
        now = self.text("index.html")
        self.replies = [
            reply("Hecho.", {"file": "index.html", "before": "Shop", "after": "Worse"})
        ]
        self.answer = False
        self.type("cambia el título otra vez")
        self.assertTrue(self.s.pending())
        self.answer = True
        self.type("me quedo con la versión vieja")
        self.assertFalse(self.s.pending())
        self.assertEqual(self.text("index.html"), now)

    def test_a_deleted_file_by_its_name(self):
        self.type("borra shop.py")
        self.type("I want shop.py back")
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_a_name_comes_back_only_right_after_the_move(self):
        self.type("renombra shop.py a store.py")
        self.assertEqual(self.text("store.py"), SHOP)
        self.type("mejor quiero el nombre de antes")
        self.assertEqual(self.text("shop.py"), SHOP)
        self.assertIsNone(self.text("store.py"))
        self.type("renombra shop.py a store.py")
        self.change("Later")
        self.assertIsNone(returning.maybe(self.s, "quiero el nombre de antes"))


class Several(Base):
    def setUp(self):
        super().setUp()
        (self.root / "about.html").write_text(PAGE)
        self.s.reset()

    def test_a_request_with_several_files_goes_back_whole(self):
        edits = [
            {"file": n, "before": "", "after": "x = 1\n"} for n in ("one.py", "two.py")
        ]
        self.replies = [reply("Hecho.", *edits)]
        self.type("crea one.py y two.py")
        self.type("/apply")
        self.assertEqual(
            returning.maybe(self.s, "quiero la versión anterior"), "/restore 1"
        )
        self.assertEqual(returning.maybe(self.s, "quiero la versión vieja"), "/restore")
        self.assertEqual(
            returning.maybe(self.s, "quiero la versión original"), "/restore 0"
        )
        self.type("quiero la versión anterior")
        self.assertIsNone(self.text("one.py") or self.text("two.py"))
        self.assertIn("Shop", self.text("index.html"))

    def test_the_page_can_mean_several(self):
        self.change("Us", name="about.html")
        self.s.interactive = True
        with patch.object(returning.view, "ask", return_value="1") as asked:
            said = self.type("restaura la página")
        self.assertIn("1 · about.html", said)
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(self.text("about.html"), PAGE)
        self.assertIn("Shop", self.text("index.html"))
        self.s.interactive = False
        self.change("Us", name="about.html")
        self.assertIn("Your files over time", self.type("restaura la página"))


class Names(Base):
    def test_a_point_cannot_have_a_name_with_another_meaning(self):
        for name in (
            "la página",
            "página",
            "original",
            "everything",
            "versión anterior",
        ):
            with (
                self.subTest(name),
                self.assertRaisesRegex(ValueError, "already means"),
            ):
                self.type(f"/timeline save {name}")
        self.type("/timeline save antes del rediseño")

    def test_capital_letters_do_not_matter(self):
        self.type("/restore Index.HTML")
        self.assertEqual(self.text("index.html"), PAGE)

    def test_the_previous_one_after_going_back_is_asked(self):
        self.change("Bakery")
        self.type("restaura la versión anterior de la página")
        self.assertIn("Shop", self.text("index.html"))
        self.s.interactive = True
        with patch.object(app.time_machine.view, "ask", return_value="") as asked:
            said = self.type("restaura la versión anterior de la página")
        asked.assert_called_once()
        self.assertIn("2 saved versions", said)
        self.assertTrue(timeline.went_back(self.s.store, "index.html"))


class Invented(Base):
    # Too long to be read as one exact request, so the model answers it.
    LINE = (
        "hola, oye, estuve viendo todo esto un buen rato con mi hermana y con unos "
        "amigos que saben de esto, y la verdad es que a todos nos gustaba bastante más "
        "la página como estaba antes, así que por favor quiero esa de vuelta"
    )

    def edit(self, title):
        return {
            "file": "index.html",
            "before": "Shop</title>",
            "after": f"{title}</title>",
        }

    def test_the_real_version_is_offered_before_approving(self):
        self.replies = [reply("He restaurado la página.", self.edit("Mi página"))]
        said = self.type(self.LINE)
        self.assertIn("▲ Not a restored version · index.html", said)
        self.assertIn("✓ Restored and checked on disk", said)
        self.assertEqual(self.text("index.html"), PAGE)
        self.assertFalse(any("Apply" in q for q in self.asked))

    def test_no_keeps_the_text_of_the_model_and_the_doubt(self):
        self.answer = lambda q: "saved before instead" not in q
        self.replies = [reply("He restaurado la página.", self.edit("Mi página"))]
        said = self.type(self.LINE)
        self.assertIn("Mi página", self.text("index.html") + str(self.s.pending()))
        self.assertIn(
            "▲ Not a restored version", said.split("the AI wrote it again\n")[1]
        )

    def test_a_true_restoration_is_not_questioned(self):
        self.replies = [reply("He restaurado la página.", self.edit("Pan"))]
        self.assertNotIn("Not a restored version", self.type(self.LINE))

    def test_after_a_no_it_does_not_ask_the_same_again(self):
        self.answer = lambda q: not q.startswith("Go back?")
        self.replies = [reply("He restaurado la página.", self.edit("Mi página"))]
        said = self.type("me quedo con la versión vieja")
        self.assertFalse(any("saved before instead" in q for q in self.asked))
        self.assertIn("▲ Not a restored version", said)

    def test_a_return_with_more_work_is_not_questioned(self):
        self.replies = [reply("He restaurado la página.", self.edit("Mi página"))]
        self.type("quiero la página vieja pero con el título Mi página")
        self.assertFalse(any("saved before instead" in q for q in self.asked))

    def test_other_work_that_says_restored_is_not_questioned(self):
        self.replies = [reply("He restaurado el menú.", self.edit("Mi página"))]
        self.type("arregla el menú roto")
        self.assertFalse(any("saved before instead" in q for q in self.asked))

    def test_a_model_that_cannot_gets_the_command_offered(self):
        self.type("borra shop.py")
        self.replies = [reply("I cannot restore deleted files.")]
        self.type("could you somehow recover what was in shop.py, please? I need it")
        self.assertEqual(self.text("shop.py"), SHOP)

    def test_versions_and_unlike_agree(self):
        since = outcome.mark(self.s.store)
        self.assertEqual(outcome.unlike(self.s, {"index.html": PAGE}, since), [])
        self.assertEqual(
            outcome.unlike(self.s, {"index.html": "new"}, since), ["index.html"]
        )


if __name__ == "__main__":
    unittest.main()
