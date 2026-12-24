"""Study keeps real progress, pauses safely and only asks what the text supports."""

import io
import json
import os
import re
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app, profiles
from continuum_code.knowledge import answers, study
from continuum_code.models.providers import Model

TEXT = """La mitosis tiene cuatro fases principales en la mayoría de las células.

La mitocondria produce la energía de la célula mediante la respiración.

El ribosoma fabrica las proteínas siguiendo el ARN mensajero.

El núcleo guarda el ADN de la célula eucariota.
"""
GOOD = [
    (
        "La mitosis tiene cuatro fases principales",
        "¿Cuántas fases tiene la mitosis?",
        "cuatro fases",
        ["dos fases", "diez fases", "ninguna fase"],
    ),
    (
        "La mitocondria produce la energía de la célula",
        "¿Qué produce la energía?",
        "La mitocondria",
        ["El núcleo", "El ribosoma", "La pared"],
    ),
    (
        "El ribosoma fabrica las proteínas",
        "¿Qué fabrica las proteínas?",
        "El ribosoma",
        ["El núcleo", "La mitocondria", "La pared"],
    ),
]


class Study(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.file = base / "celula.txt"
        self.file.write_text(TEXT)
        self.s = self.open("Companion")
        self.enterContext(patch("continuum_code.core.app.yes", return_value=True))
        self.enterContext(
            patch(
                "continuum_code.memory.context_window.loaded_limit",
                return_value=(8192, True),
            )
        )
        self.items = list(GOOD)
        self.enterContext(patch.object(study, "ask", side_effect=self.reply))
        self.enterContext(
            patch.object(answers, "ask", side_effect=AssertionError("no model"))
        )

    def open(self, name):
        session = app.Session(None, profile=profiles.Profile(name, "Companion"))
        session.model = Model("LM Studio", "m")
        self.addCleanup(session.store.db.close)
        return session

    def reply(self, model, messages, **options):
        keys = ("source", "quote", "question", "answer", "wrong")
        return {
            "questions": [
                dict(zip(keys, ("1", *item), strict=True)) for item in self.items
            ]
        }

    def run_line(self, line, *said, session=None):
        with (
            redirect_stdout(io.StringIO()) as out,
            patch.object(study.view, "ask", side_effect=said),
        ):
            (session or self.s).command(line)
        return out.getvalue()

    def prepare(self):
        self.run_line(f"/library add {self.file}")
        return self.run_line("/study new 3")

    def test_unsupported_questions_are_left_out(self):
        self.items += [
            ("La luna es de queso y pan", "¿De qué es?", "queso", ["a", "b", "c"]),
            (
                "El núcleo guarda el ADN de la célula",
                "¿Qué guarda?",
                "un tesoro pirata antiguo",
                ["a", "b", "c"],
            ),
            (
                "El núcleo guarda el ADN de la célula",
                "¿Qué guarda?",
                "el ADN",
                ["El adn", "b", "c"],
            ),
            (
                "El núcleo guarda el ADN de la célula",
                "¿Cuánto?",
                "ADN 46",
                ["a", "b", "c"],
            ),
        ]
        self.items.append((GOOD[1][0], "¿Quién da energía?", *GOOD[1][2:]))
        text = self.prepare()
        self.assertIn("Set 1 · 3 questions", text)
        self.assertIn("4 left out", text)
        self.assertIn("3 cards · 3 to review", self.run_line("/study"))

    def test_review_saves_each_card_and_gives_hints(self):
        self.prepare()
        text = self.run_line(
            "/study review",
            "h",
            "h",
            "h",
            "h",
            "cuatro fases",
            "9",
            "3",
            KeyboardInterrupt,
        )
        self.assertIn("Hint · “La mitosis tiene ___ ___ principales”", text)
        self.assertIn("2 words, starts with c", text)
        self.assertIn("No more hints", text)
        self.assertNotIn("[4]", text)
        self.assertIn("Exactly the same", text)
        self.assertIn("again in 2 days", text)
        self.assertIn("1 reviewed · 2 left", text)
        self.s = self.open("Companion")
        self.assertIn("2 to review", self.run_line("/study"))
        text = self.run_line("/study review", "", "1", "x", "4")
        self.assertIn("again in 10 minutes", text)
        self.assertIn("Nothing to review now", self.run_line("/study review"))
        text = self.run_line("/study progress")
        self.assertIn("3 cards · 0 well known · 2 learning · 1 new or missed", text)
        self.assertIn("Remembered 2 of 3", text)
        self.assertIn("1 day in a row", text)

    def answer(self, right=True):
        """Look up the letter of the right or of a wrong option."""
        row = study._open_exam(self.s.store, None)
        questions, given = json.loads(row["questions"]), json.loads(row["answers"])
        order = questions[len(given)][1]
        return "ABCD"[order.index(0 if right else 1)]

    def test_an_exam_continues_after_closing(self):
        self.prepare()
        self.run_line("/study exam 1", KeyboardInterrupt)
        text = self.run_line("/study exam", self.answer(), KeyboardInterrupt)
        self.assertIn("paused", text)
        self.assertNotIn("Correct", text)
        self.s = self.open("Companion")
        self.assertIn("paused exam", self.run_line("/study"))
        text = self.run_line("/study exam", "h", self.answer(False), KeyboardInterrupt)
        self.assertIn("Continuing your exam at question 2", text)
        text = self.run_line("/study exam", "z", self.answer())
        self.assertIn("Result · 2 of 3 · 1 with hints", text)
        self.assertEqual(text.count("Correct ·"), 1)
        self.assertRegex(self.run_line("/study progress"), r"Exam .* · 2 of 3")
        # Only the missed card gets a review mark.
        rows = self.s.store.db.execute("SELECT grade,exam FROM study_reviews")
        self.assertEqual([tuple(r) for r in rows], [(0, 1)])

    def test_spacing_grows_and_a_miss_starts_again(self):
        days, ease, seen = 0, 2.5, []
        for _ in range(8):
            days, ease = study.schedule(days, ease, 2)
            seen.append(days)
        self.assertEqual(seen[:2], [2, 5])
        self.assertEqual(seen, sorted(seen))
        self.assertLessEqual(max(seen), 365)
        self.assertEqual(study.schedule(100, 2.5, 0)[0], 0)
        easy = [study.schedule(10, 2.5, g)[0] for g in range(4)]
        self.assertEqual(easy, sorted(easy))

    def test_profiles_removal_and_missing_documents(self):
        with self.assertRaisesRegex(ValueError, "needs a document"):
            self.s.command("/study new")
        self.prepare()
        guest = self.open("Guest")
        self.assertIn("Nothing to study", self.run_line("/study", session=guest))
        for line in ("/study review 1", "/study remove 1", "/study cards 1"):
            with self.assertRaises(ValueError):
                guest.command(line)
        self.assertIn("3 study cards still quote", self.run_line("/library remove 1"))
        self.assertIn("mitosis", self.run_line("/study cards 1"))
        self.run_line("/study drop 1")
        self.assertIn("2 cards", self.run_line("/study"))
        self.run_line("/study remove 1")
        for table in ("study_sets", "study_cards", "study_exams", "study_reviews"):
            rows = self.s.store.db.execute(f"SELECT count(*) FROM {table}")
            self.assertEqual(rows.fetchone()[0], 0)

    def test_streak_counts_real_days(self):
        self.prepare()
        card = study._cards(self.s.store)[0]
        now = time.time()
        for back in (1, 2, 4):
            study.grade_card(self.s.store, card, 2, now=now - back * study.DAY)
        text = "\n".join(study.progress(self.s.store, now))
        self.assertTrue(re.search(r"3 reviews · 2 days in a row", text), text)


if __name__ == "__main__":
    unittest.main()
