"""Choosing a model by what was really seen of it. Results here are invented."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from continuum_code.core import outcome
from continuum_code.memory.context_window import Budget
from continuum_code.models import adaptive, model_router, performance, providers
from continuum_code.models.adaptive import Seen
from continuum_code.models.eval_tasks import SUITE, TASKS
from continuum_code.models.model_rank import Candidate, choose
from continuum_code.models.providers import Model
from tests.integration.test_trust import Project

NAMES = ("alpha-7b", "beta-7b")
FIX = "fix the total in shop.py"


class Kinds(unittest.TestCase):
    def test_kinds_in_both_languages(self):
        for kind, texts in {
            "fix": ("corrige el total", "the menu is broken", "arregla esto"),
            "hard": (
                "refactoriza el módulo",
                "change app.py and style.css",
                "rename it in all the files",
            ),
            "chat": ("¿Qué es una lista?", "explain this function", "hola"),
            "change": ("crea una página", "add a button", "how do I add a button?"),
        }.items():
            for text in texts:
                self.assertEqual(adaptive.kind(text), kind, text)


class Results(unittest.TestCase):
    def test_unknown_is_not_good_or_bad(self):
        self.assertIsNone(Seen().rate)
        self.assertEqual(Seen().why(), "not measured here")

    def test_few_results_never_beat_many(self):
        self.assertLess(Seen(proved=1).rate, Seen(0, 0, 27, 30).rate)

    def test_a_difference_that_can_be_chance_is_no_difference(self):
        self.assertAlmostEqual(adaptive.by_chance((3, 3), (0, 3)), 0.1)
        self.assertEqual(adaptive.by_chance((3, 3), (0, 0)), 1)
        self.assertFalse(adaptive.differ(Seen(0, 0, 28, 30), Seen(0, 0, 25, 30)))
        self.assertTrue(adaptive.differ(Seen(0, 0, 28, 30), Seen(0, 0, 9, 30)))
        self.assertFalse(adaptive.differ(Seen(0, 0, 30, 30), None))


class Choice(unittest.TestCase):
    def pick(self, first, second, loaded=1, **more):
        items = [
            Candidate(Model("LM Studio", name), 4808, 0.002, cost=0, rate=seen.rate,
                      loaded=i == loaded)
            for i, (name, seen) in enumerate(zip(NAMES, (first, second), strict=True))
        ]  # fmt: skip
        known = {
            ("LM Studio", n): s for n, s in zip(NAMES, (first, second), strict=True)
        }
        items = adaptive.compare(items, known, items[loaded].model, 400)
        return choose(items, "hola", 400, "auto", **more).model.name

    def test_stays_with_the_loaded_model_without_a_real_reason(self):
        self.assertEqual(self.pick(Seen(), Seen()), NAMES[1])
        self.assertEqual(self.pick(Seen(0, 0, 28, 30), Seen(0, 0, 25, 30)), NAMES[1])
        self.assertEqual(self.pick(Seen(0, 0, 30, 30), Seen()), NAMES[1])

    def test_changes_when_the_results_are_clearly_better(self):
        self.assertEqual(self.pick(Seen(0, 0, 28, 30), Seen(0, 0, 9, 30)), NAMES[0])

    def test_never_changes_to_a_clearly_worse_one(self):
        self.assertEqual(self.pick(Seen(0, 0, 9, 30), Seen(0, 0, 28, 30)), NAMES[1])

    def test_the_person_decides_between_equals(self):
        chosen = Model("LM Studio", NAMES[0])
        self.assertEqual(self.pick(Seen(), Seen(), preferred=chosen), NAMES[0])


class InAProject(Project):
    def setUp(self):
        super().setUp()
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.s.model = Model("LM Studio", NAMES[1])
        self.enterContext(
            patch.object(
                providers, "models", lambda p: [*NAMES] if p == "LM Studio" else []
            )
        )
        self.loaded = {NAMES[1]}
        self.enterContext(
            patch.object(
                Budget, "for_model", lambda m: Budget(8192, m.name in self.loaded)
            )
        )
        self.fits = self.enterContext(
            patch.object(performance, "fits", return_value=True)
        )

    def measured(self, name, good):
        results = {
            t.name: ["pass" if i < good else "wrong", 1] for i, t in enumerate(TASKS)
        }
        with self.s.store.db as db:
            db.execute(
                """INSERT INTO evaluations(created,version,suite,provider,model,
                   seconds,calls,settings,results)
                   VALUES(1,'test',?,'LM Studio',?,1,1,'{}',?)""",
                (SUITE, name, json.dumps(results)),
            )

    def receipt(self, state, on_disk="as written", provider="LM Studio"):
        body = {
            "kind": "fix",
            "state": state,
            "models": [{"provider": provider, "model": NAMES[1], "calls": 1}],
            "files": [{"name": "shop.py", "on_disk": on_disk}],
        }
        columns = {
            row["name"]: ""
            for row in self.s.store.db.execute("PRAGMA table_info(receipts)")
            if row["name"] != "id"
        }
        columns |= {"project": self.s.store.key, "body": json.dumps(body)}
        with self.s.store.db as db:
            db.execute(
                f"INSERT INTO receipts({','.join(columns)}) "
                f"VALUES({','.join('?' * len(columns))})",
                tuple(columns.values()),
            )

    def test_receipts_count_only_what_the_model_did(self):
        for state in (outcome.VERIFIED, outcome.FAILED, outcome.WAITING):
            self.receipt(state)
        self.receipt(outcome.PARTIAL, on_disk="different")
        found = adaptive.seen(self.s.store, "fix")["LM Studio", NAMES[1]]
        self.assertEqual((found.proved, found.failed), (1, 1))
        self.assertFalse(adaptive.seen(self.s.store, "hard"))

    def test_a_computer_of_the_user_has_one_name(self):
        self.receipt(outcome.VERIFIED, provider="Node lab")
        self.assertIn(("node:lab", NAMES[1]), adaptive.seen(self.s.store, "fix"))

    def test_the_router_says_why(self):
        self.measured(NAMES[0], 30)
        self.measured(NAMES[1], 5)
        self.s.command("/router auto")
        self.s.command("/router preview " + FIX)
        text = self.out.getvalue()
        self.assertIn("LM Studio · alpha-7b", text)
        self.assertRegex(text, r"Why · \d+ of \d+ tasks like this in /eval")
        self.assertIn("it has to load first", text)

    def test_a_server_that_does_not_say_what_is_loaded(self):
        self.loaded.clear()
        for item in model_router.candidates(self.s, "auto"):
            self.assertIsNone(item.loaded)

    def test_an_estimate_never_rules_out_the_model_in_use(self):
        self.fits.return_value = False
        found = {i.model.name: i.available for i in model_router.candidates(self.s, "")}
        self.assertEqual(found, {NAMES[0]: False, NAMES[1]: True})

    def test_suggestion_after_failure(self):
        self.assertEqual(adaptive.suggestion(self.s, FIX), "")
        self.measured(NAMES[0], 30)
        self.measured(NAMES[1], 28)
        self.assertEqual(adaptive.suggestion(self.s, FIX), "")
        self.measured(NAMES[1], 5)
        self.assertIn("alpha-7b did better", adaptive.suggestion(self.s, FIX))
        self.assertEqual(adaptive.suggestion(self.s, "hola"), "")
        self.fits.return_value = False
        self.assertEqual(adaptive.suggestion(self.s, FIX), "")

    def test_never_suggests_a_removed_model(self):
        self.measured("gone-7b", 30)
        self.measured(NAMES[1], 5)
        self.assertEqual(adaptive.suggestion(self.s, FIX), "")

    def test_said_once_and_only_after_a_failure(self):
        self.measured(NAMES[0], 30)
        self.measured(NAMES[1], 5)
        for state, times in (
            (outcome.VERIFIED, 0),
            (outcome.WAITING, 0),
            (outcome.FAILED, 1),
            (outcome.FAILED, 1),
        ):
            self.s.outcome = outcome.Outcome(state)
            self.s.suggest(FIX)
            self.assertEqual(self.out.getvalue().count("did better"), times)


if __name__ == "__main__":
    unittest.main()
