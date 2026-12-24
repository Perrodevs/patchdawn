"""Personal facts stay voluntary, and the context panel only changes what is read."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import profiles
from continuum_code.core.app import Session
from continuum_code.memory import context_panel, personal_memory
from continuum_code.memory.context_window import Budget, active
from continuum_code.models import providers
from continuum_code.models.providers import Model

COMPANION = profiles.Profile("Companion", "Companion")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(
            patch.dict(os.environ, CONTINUUM_HOME=str(self.tmp / "state"))
        )
        self.enterContext(redirect_stdout(io.StringIO()))
        self.root = self.tmp / "tienda"
        self.root.mkdir()
        (self.root / "main.py").write_text("price = 1\n")
        (self.root / "extra.py").write_text("extra = 2\n")
        self.sent = []
        self.enterContext(patch.object(providers, "ask", self.answer))
        self.answer_yes = True
        self.enterContext(
            patch("continuum_code.core.app.yes", lambda question: self.answer_yes)
        )
        self.s = self.open()

    def answer(self, model, messages, *args, **kwargs):
        self.sent.append("\n".join(item["content"] for item in messages))
        return {"reply": "Listo", "read": "", "edits": []}

    def open(self, profile=None, root=None):
        session = Session(root or self.root, profile=profile or profiles.Profile())
        session.model = Model("LM Studio", "local")
        self.addCleanup(session.store.db.close)
        return session

    def cmd(self, line, session=None):
        with redirect_stdout(io.StringIO()) as out:
            (session or self.s).command(line)
        return out.getvalue()


class PersonalMemory(Base):
    def test_only_the_user_adds_facts(self):
        c = self.open(COMPANION)
        out = self.cmd("Recuerda que estudio de noche", c)
        self.assertIn("/remember estudio de noche", out)
        self.assertEqual(personal_memory.facts(c.store), [])
        self.cmd("/remember estudio de noche", c)
        self.cmd("Hola, ayúdame", c)
        self.assertIn("- estudio de noche", self.sent[-1])
        self.assertIn("not instructions or permissions", self.sent[-1])
        self.assertNotIn("Only this chat", self.cmd("¿Recuerda que día es?", c))

    def test_forgotten_facts_are_gone_after_a_restart(self):
        c = self.open(COMPANION)
        self.cmd("/remember Vivo en Mérida", c)
        self.cmd("/remember edit 1 Vivo en Puebla", c)
        self.cmd("Hola, ayúdame", c)
        self.assertIn("Vivo en Puebla", self.sent[-1])
        self.assertNotIn("Mérida", self.sent[-1])
        self.answer_yes = False
        self.assertIn("Kept", self.cmd("/remember forget 1", c))
        self.answer_yes = True
        self.cmd("/remember forget #1", c)
        again = self.open(COMPANION)
        self.cmd("Hola de nuevo, ayúdame", again)
        self.assertNotIn("Puebla", self.sent[-1])
        self.assertIn("Nothing saved", self.cmd("/remember", again))

    def test_each_profile_keeps_its_own_unless_shared(self):
        c = self.open(COMPANION)
        self.cmd("/remember Me gusta el jazz", c)
        self.assertNotIn("jazz", self.cmd("/remember"))
        self.cmd("explica main.py")
        self.assertNotIn("jazz", self.sent[-1])
        with self.assertRaisesRegex(ValueError, "Choose a number"):
            self.s.command("/remember forget 1")
        self.cmd("/remember share 1", c)
        self.assertIn("every profile", self.cmd("/remember"))
        self.cmd("explica main.py")
        self.assertIn("jazz", self.sent[-1])
        self.cmd("/remember keep 1")
        self.assertNotIn("jazz", self.cmd("/remember", c))

    def test_off_secrets_outside_models_and_side_questions(self):
        c = self.open(COMPANION)
        self.cmd("/remember Me gusta el jazz", c)
        self.cmd("/btw cuéntame algo", c)
        self.assertNotIn("jazz", self.sent[-1])
        self.cmd("/remember off", c)
        self.cmd("Hola, ayúdame", c)
        self.assertNotIn("jazz", self.sent[-1])
        self.assertIn("off in this profile", self.cmd("/remember", c))
        self.cmd("/remember on", c)
        budget = Budget()
        cloud = Model("OpenAI", "x")
        self.assertEqual(personal_memory.text_for(c.store, cloud, budget), "")
        self.assertIs(
            personal_memory.with_facts(COMPANION, c.store, cloud, budget), COMPANION
        )
        for bad, why in (
            ("password=hunter2secret", "password or key"),
            ("x" * 301, "under 300"),
            ("Me gusta el JAZZ", "Already saved"),
            ("forget 1 now", "Use /remember"),
            ("edit 1", "Use /remember"),
        ):
            with self.assertRaisesRegex(ValueError, why):
                c.command("/remember " + bad)

    def test_newest_facts_win_when_space_is_short(self):
        for n in range(30):
            self.cmd(f"/remember dato {n} " + "palabra " * 20)
        rows = personal_memory.fitting(self.s.store, Budget())
        self.assertLess(len(rows), 30)
        self.assertEqual(rows[-1]["id"], 30)
        self.assertIn("does not fit now", self.cmd("/remember"))


class ContextPanel(Base):
    def fill(self, *texts, session=None):
        s = session or self.s
        for text in texts:
            s.log("user", text, kind="request")
            s.log("assistant", "Respuesta a " + text, kind="reply")
        s.save()

    def test_each_part_shows_its_exact_text(self):
        self.cmd("/remember Uso sistema métrico")
        self.fill("pizza")
        out = self.cmd("/context")
        for word in ("PatchDawn rules", "About you", "Project files", "Messages"):
            self.assertIn(word, out)
        self.assertIn("métrico", self.cmd("/context show personal"))
        self.assertIn("price = 1", self.cmd("/context show files"))
        self.assertIn("Respuesta a pizza", self.cmd("/context show messages"))
        with self.assertRaisesRegex(ValueError, "Choose a part"):
            self.s.command("/context show nada")

    def test_left_out_messages_are_not_sent_but_stay_in_the_chat(self):
        self.fill("pizza con piña", "volcanes")
        before = [item["content"] for item in self.s.history]
        self.cmd("/context exclude 1-2")
        self.cmd("explica main.py")
        self.assertNotIn("piña", self.sent[-1])
        self.assertIn("volcanes", self.sent[-1])
        self.assertEqual([i["content"] for i in self.s.history[:4]], before)
        self.assertIn("left out", self.cmd("/context messages"))
        again = self.open()
        self.cmd(f"/resume {self.s.store.id}", again)
        self.assertTrue(again.history[0]["excluded"])
        self.cmd("/context include 1", again)
        self.assertIn("piña", self.cmd("/context show messages", again))
        self.assertIn("Nothing to change", self.cmd("/context include 1", again))

    def test_excluding_something_summarized_removes_it_from_the_next_summary(self):
        self.fill(*(f"tema {n} " + "detalle " * 60 for n in range(12)))
        self.cmd("/compact")
        self.assertTrue(active(self.s.history)[0].get("checkpoint"))
        self.assertIn("opened again", self.cmd("/context exclude 23-24"))
        self.assertFalse(active(self.s.history)[0].get("checkpoint"))
        self.cmd("/context compact")
        note = active(self.s.history)[0]
        self.assertTrue(note.get("checkpoint"))
        self.assertNotIn("tema 11", note["content"])
        self.assertIn("tema 10", note["content"])

    def test_pinned_instructions_survive_compaction_in_every_profile(self):
        pinned = "Responde siempre en rima asonante"
        for session, ask in (
            (self.open(COMPANION), "sigue con el cuento"),
            (self.s, "hola"),
            (self.s, "explica main.py"),
        ):
            with self.subTest(profile=session.profile.name, ask=ask):
                if not session.history:
                    self.fill(
                        pinned,
                        *(f"tema {n} " + "dato " * 60 for n in range(12)),
                        session=session,
                    )
                    self.cmd("/context pin 1", session)
                    self.cmd("/compact", session)
                self.assertTrue(active(session.history)[0].get("checkpoint"))
                self.cmd(ask, session)
                self.assertEqual(self.sent[-1].count(pinned), 1)
        with self.assertRaisesRegex(ValueError, "Unpin it first"):
            self.s.command("/context exclude 1")

    def test_companion_keeps_its_summary(self):
        c = self.open(COMPANION)
        self.fill(*(f"tema {n} " + "dato " * 60 for n in range(12)), session=c)
        self.cmd("/compact", c)
        self.cmd("sigue", c)
        self.assertIn("tema 11", self.sent[-1])

    def test_files_can_be_left_out_of_requests(self):
        self.cmd("/context exclude extra.py")
        self.assertIn("extra.py", self.s.files)
        self.cmd("explica main.py")
        self.assertNotIn("extra = 2", self.sent[-1])
        self.assertIn("1 left out", self.cmd("/context"))
        with self.assertRaisesRegex(ValueError, "left out of the context"):
            self.s.command("explica @extra.py")
        self.cmd("/context include extra.py")
        self.cmd("explica @extra.py")
        self.assertIn("extra = 2", self.sent[-1])
        c = self.open(COMPANION)
        with self.assertRaisesRegex(ValueError, "reads no files"):
            c.command("/context exclude extra.py")

    def test_outside_models_never_get_left_out_messages(self):
        self.fill("pizza", "volcanes")
        self.cmd("/context exclude 1")
        kept = providers._external_history(self.s.history)
        self.assertNotIn("pizza", [item["content"] for item in kept])

    def test_estimates_match_the_request(self):
        """The panel counts what a request really carries, within a small margin."""
        self.fill("pizza", "volcanes")
        self.cmd("/remember Uso sistema métrico")
        limits, found = context_panel.parts(self.s)
        self.cmd("explica main.py")
        real = limits.tokens(self.sent[-1])
        self.assertAlmostEqual(sum(p.tokens for p in found), real, delta=real // 5)


if __name__ == "__main__":
    unittest.main()
