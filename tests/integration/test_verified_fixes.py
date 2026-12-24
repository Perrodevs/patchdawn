"""A green suite and evidence for a specific fix are separate claims."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.execution import runner

BAD = "def price(n):\n    return n + 5\n"
GOOD = BAD.replace("+", "*")
TEST = """import unittest
import shop

class Receipt(unittest.TestCase):
    def test_price(self):
        self.assertEqual(shop.price(3), 15)

    def test_smoke(self):
        self.assertTrue(callable(shop.price))
"""


class VerifiedFixes(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(tmp / "state")))
        self.root = tmp / "store"
        self.root.mkdir()
        self.path = self.root / "shop.py"
        self.path.write_text(BAD)
        self.test_file = self.root / "test_shop.py"
        self.test_file.write_text(TEST)
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.s = app.Session(self.root)
        self.addCleanup(self.s.store.db.close)
        self.s.files["shop.py"] = GOOD
        self.yes = self.enterContext(patch.object(app, "yes", return_value=True))

    def report(self):
        self.s.command("/test")
        self.assertEqual(self.path.read_text(), BAD)
        self.assertEqual(self.test_file.read_text(), self.s.files["test_shop.py"])
        return self.s.history[-1]["content"]

    def test_failed_test_passes_in_an_independent_copy(self):
        report = self.report()
        self.assertIn("original once", self.yes.call_args.args[0])
        self.assertIn("Fix verified", report)
        self.assertIn("test_shop.Receipt.test_price", report)
        self.assertIn("failed before", self.out.getvalue())
        self.assertTrue(self.s.history[-1]["pending_test"])
        self.assertEqual(self.s.history[-1]["uncovered"], {"shop.py": []})

    def test_already_green_does_not_prove_a_fix(self):
        self.test_file.write_text(
            TEST.replace("shop.price(3), 15", "shop.price(0) >= 0, True")
        )
        self.assertIn("already passed", self.report())
        self.assertTrue(self.s.history[-1]["pending_test"])
        self.assertNotIn("Fix verified", self.out.getvalue())

    def test_unchanged_failure_is_not_fixed(self):
        self.s.files["shop.py"] = BAD.replace("+", "-")
        self.assertIn("Fix not demonstrated", self.report())
        self.assertFalse(self.s.history[-1]["pending_test"])

    def test_no_false_evidence_if_a_case_is_skipped_or_vanishes(self):
        for extra in (
            "    @unittest.skipIf(shop.price(3) == 15, 'hidden')\n",
            "    @unittest.expectedFailure\n",
        ):
            with self.subTest(extra=extra):
                self.test_file.write_text(
                    TEST.replace("    def test_price", extra + "    def test_price")
                )
                self.assertIn("Fix not demonstrated", self.report())
        self.test_file.write_text(
            TEST + "\nif shop.price(3) == 15:\n    del Receipt.test_price\n"
        )
        self.assertIn("Fix not demonstrated", self.report())
        self.assertTrue(self.s.history[-1]["pending_test"])

    def test_changed_test_script_cannot_supply_its_own_proof(self):
        self.s.files["test_shop.py"] = TEST.replace("shop.price(3), 15", "1, 1")
        self.assertFalse(
            app.project_tests.comparable(self.s, self.s.base, self.s.files)
        )
        with (
            patch.object(runner, "run_suite") as run,
            self.assertRaisesRegex(ValueError, "protected file"),
        ):
            self.s.command("/test")
        run.assert_not_called()
        self.assertEqual(self.test_file.read_text(), TEST)

    def test_module_teardown_error_prevents_a_claim(self):
        self.test_file.write_text(
            TEST + "\ndef tearDownModule():\n    assert shop.price(3) == 15\n"
        )
        self.assertIn("Fix not demonstrated", self.report())
        self.assertTrue(self.s.history[-1]["pending_test"])

    def test_fixture_errors_are_not_failures_in_a_test_method(self):
        self.test_file.write_text(
            TEST.replace(
                "    def test_price",
                "    def setUp(self):\n        self.assertEqual(shop.price(3), 15)\n"
                "    def test_price",
            )
        )
        self.assertIn("Fix not demonstrated", self.report())
        self.assertTrue(self.s.history[-1]["pending_test"])

    def test_retry_receives_only_the_proposal_failure(self):
        from continuum_code.memory.context_window import Budget

        self.s.reset()
        self.s.mode = "isolated"
        self.test_file.write_text(
            TEST.replace(
                "self.assertEqual(shop.price(3), 15)",
                "self.assertEqual(shop.price(3), 15, 'BASE_ONLY' if shop.price(3) == 8 else 'RETRY_THIS')",
            )
        )
        changes = [
            {
                "reply": "edit",
                "edits": [{"file": "shop.py", "before": before, "after": after}],
            }
            for before, after in (("n + 5", "n - 5"), ("n - 5", "n * 5"))
        ]
        self.yes.side_effect = lambda prompt: prompt.startswith("Run ")
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(app, "propose", side_effect=changes) as propose,
            patch("builtins.input", return_value="n"),
        ):
            self.s.command("Fix price in shop.py")
        self.assertEqual(propose.call_count, 2, self.out.getvalue())
        feedback = propose.call_args.args[4]
        self.assertIn("RETRY_THIS", feedback)
        self.assertNotIn("15 : BASE_ONLY", feedback)
        self.assertIn("Fix verified", self.out.getvalue())
        self.assertEqual(self.out.getvalue().count("Before · original"), 1)
        self.assertEqual(self.path.read_text(), BAD)

    def test_declining_does_not_run_even_the_baseline(self):
        self.yes.return_value = False
        with patch.object(runner, "run_suite") as run:
            self.s.command("/test")
        run.assert_not_called()
        self.assertEqual(self.path.read_text(), BAD)

    def test_one_baseline_across_retries_and_no_baseline_without_proposal(self):
        calls = []
        original = runner.run_suite

        def track(files, *args, **kwargs):
            calls.append(files["shop.py"])
            return original(files, *args, **kwargs)

        with patch.object(runner, "run_suite", side_effect=track):
            self.s.files["shop.py"] = BAD.replace("+", "-")
            self.assertTrue(self.s.authorize())
            self.assertFalse(self.s.check()[0])
            self.s.files["shop.py"] = GOOD
            self.assertTrue(self.s.check()[0])
            self.assertIn("Fix verified", self.s.history[-1]["content"])
            self.s.reset()
            self.s.command("/test")
        self.assertEqual(calls, [BAD, BAD.replace("+", "-"), GOOD, BAD])

    def test_changed_inputs_require_consent_again(self):
        self.assertTrue(self.s.authorize())
        self.test_file.write_text(TEST + "# different\n")
        with (
            patch.object(runner, "run_suite") as run,
            self.assertRaisesRegex(ValueError, "authorize"),
        ):
            self.s.check()
        run.assert_not_called()

    def test_no_evidence_reused_when_the_project_changes(self):
        self.assertTrue(self.s.authorize())
        self.assertTrue(self.s.check()[0])
        (self.root / "other.py").write_text("VALUE = 2\n")
        self.assertTrue(self.s.check()[0])
        self.assertIn("Fix not demonstrated", self.s.history[-1]["content"])
