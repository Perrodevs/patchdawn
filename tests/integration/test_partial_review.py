"""Keep some parts of a proposal, reject others and never reuse old results."""

import os
import random
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.execution import runner
from continuum_code.workspace import partial

OLD = "def one():\n    return 1\n\n\n\n\n\ndef two():\n    return 2\n"
NEW = "def one():\n    return 10\n\n\n\n\n\ndef two():\n    return 20\n"
TEST = (
    "import unittest\nimport shop\nclass T(unittest.TestCase):\n"
    " def test_one(self): self.assertIn(shop.one(), (1, 10))\n"
)


def edit(old, new, name="shop.py"):
    return {
        "reply": "Done.",
        "read": "",
        "edits": [{"file": name, "before": old, "after": new}],
    }


class Parts(unittest.TestCase):
    def test_any_selection_rebuilds_both_ends_exactly(self):
        random.seed(7)
        for _ in range(3000):
            lines = ["a\n", "b\n", "c\r\n", "\n", "d\x0ce\n"]
            old = "".join(random.choices(lines, k=random.randrange(12)))
            new = "".join(random.choices(lines, k=random.randrange(12)))
            old += random.choice(["", "end"])
            new += random.choice(["", "end", "fin"])
            found = partial.parts("a", old, new)
            self.assertEqual(partial.select(old, new, found, set(found)), new)
            self.assertEqual(partial.select(old, new, found, set()), old)
            for part in found:
                list(partial.show(part, old, new))

    def test_a_new_file_is_one_part(self):
        found = partial.parts("a", None, "x\ny\n")
        self.assertEqual(len(found), 1)
        self.assertIsNone(partial.select(None, "x\ny\n", found, set()))
        self.assertEqual(partial.added(None, "x\ny\n"), [1, 2])

    def test_line_ranges(self):
        self.assertEqual(partial.places([3, 5, 4, 9]), "3-5, 9")
        self.assertEqual(partial.added(OLD, NEW), [2, 9])


class Pick(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "shop"
        self.root.mkdir()
        (self.root / "shop.py").write_text(OLD)
        self.asked = []
        self.answers = {}
        self.enterContext(patch.object(app, "yes", side_effect=self.confirm))
        self.enterContext(redirect_stdout(StringIO()))
        self.s = app.Session(self.root)
        self.addCleanup(self.s.store.db.close)
        self.s.interactive = True

    def confirm(self, question):
        self.asked.append(question)
        return next((v for k, v in self.answers.items() if k in question), True)

    def propose(self, *results):
        return patch.object(app, "propose", side_effect=results)

    def pick(self, *keys, name=""):
        with (
            patch.object(partial.console_view, "ask", side_effect=keys),
            redirect_stdout(StringIO()) as out,
        ):
            self.s.command("/pick " + name)
        return out.getvalue()

    def start(self, tests=False):
        if tests:
            (self.root / "test_shop.py").write_text(TEST)
        self.answers["Apply"] = False
        with self.propose(edit(OLD, NEW)):
            self.s.command("change both")

    def disk(self):
        return (self.root / "shop.py").read_text()

    def test_a_selection_is_tested_again_before_it_can_be_applied(self):
        self.start(tests=True)
        self.assertIs(app.latest_check(self.s.history)[0], True)
        self.asked.clear()
        self.answers["Run unittest"] = False
        self.pick("y", "n")
        self.assertTrue(any("Run unittest" in q for q in self.asked))
        # Declining the run leaves a proposal that says it is unverified.
        self.assertEqual(app.latest_check(self.s.history), (None, None))
        self.assertIn("Unverified", app.apply_question(self.s, ""))
        self.assertIn("Not tested yet", partial.status(self.s))
        self.assertEqual(self.disk(), OLD)

        self.answers = {}
        self.s.command("/test")
        self.assertIn("Passed for this exact proposal", partial.status(self.s))
        self.s.command("/apply")
        self.assertEqual(self.disk(), OLD.replace("return 1\n", "return 10\n"))

    def test_rejecting_everything_discards_the_proposal(self):
        self.start()
        self.pick("d")
        self.assertEqual(self.s.pending(), {})
        self.assertEqual(self.disk(), OLD)

    def test_cancel_keep_all_and_back_leave_the_proposal_alone(self):
        self.start()
        before = dict(self.s.files)
        with self.assertRaises(KeyboardInterrupt):
            self.pick("n", KeyboardInterrupt)
        self.assertEqual(self.s.files, before)
        self.pick("n", "b", "?", "y", "y")
        self.assertEqual(self.s.files, before)
        self.answers["Drop the rejected"] = False
        self.pick("n", "y")
        self.assertEqual(self.s.files, before)

    def test_a_new_file_can_be_rejected(self):
        with self.propose(edit("", "x = 1\n", "new.py")):
            self.answers["Apply"] = False
            self.s.command("add a file")
        self.pick("n")
        self.assertNotIn("new.py", self.s.files)
        self.assertFalse((self.root / "new.py").exists())

    def test_a_comment_reaches_the_model_with_its_part(self):
        self.start()
        fix = NEW.replace("20", "21")
        with patch.object(
            app, "propose", side_effect=[edit("    return 20", "    return 21")]
        ) as call:
            self.pick("n", "c", "use 21 here")
        request = call.call_args[0][3]
        self.assertIn("use 21 here", request)
        self.assertIn("return 20", request)
        self.assertIn("near line 9", request)
        self.assertNotIn("return 10", request)
        self.assertEqual(self.s.files["shop.py"], fix.replace("10", "1"))
        self.assertEqual(self.disk(), OLD)

    def test_a_revision_asks_before_it_touches_another_file(self):
        self.start()
        self.answers["Additional files"] = False
        with self.propose(edit("", "y = 1\n", "other.py")):
            self.pick("y", "c", "explain")
        self.assertNotIn("other.py", self.s.files)
        self.assertEqual(self.s.files["shop.py"], NEW)

    def test_new_lines_without_a_test_are_named(self):
        self.start(tests=True)
        self.assertEqual(partial.uncovered(self.s), {"shop.py": [9]})
        with redirect_stdout(StringIO()) as out:
            self.s.command("/diff")
        lines = out.getvalue().splitlines()
        self.assertIn("no test ran line 9", lines[lines.index("+    return 20") + 1])
        self.assertIn("1 new line never ran", out.getvalue())


class ReachedLines(unittest.TestCase):
    def measure(self, source, body, wanted=None):
        files = {
            "shop.py": source,
            "test_shop.py": "import unittest\nclass T(unittest.TestCase):\n def test_a(self):\n"
            + body,
        }
        found = runner.Reached(
            {"shop.py": wanted or list(range(1, source.count("\n") + 1))}
        )
        with redirect_stdout(StringIO()):
            passed, log = runner.test(files, reached=found)
        self.assertNotIn("reached-", log)
        return passed, found.missed

    def test_only_code_that_never_ran_is_reported(self):
        source = (
            '"""Doc."""\n\ndef f(x):\n    # note\n    if x:\n        return 1\n'
            "    return [\n        y for y in ()\n    ]\n"
        )
        self.assertEqual(
            self.measure(source, "  import shop; shop.f(1)\n"),
            (True, {"shop.py": [7, 8]}),
        )

    def test_a_file_that_no_test_imports_is_all_new(self):
        self.assertEqual(
            self.measure("x = 1\ny = 2\n", "  pass\n"), (True, {"shop.py": [1, 2]})
        )

    def test_a_failure_still_fails_and_a_forged_report_adds_no_lines(self):
        passed, missed = self.measure("x = 1\n", "  self.fail()\n")
        self.assertFalse(passed)
        self.assertEqual(missed, {"shop.py": [1]})
        found = runner.Reached({"a.py": [1, 2]})
        found.take(b'ok\nT {"a.py": [2, 99, "x"], "b.py": [1]}\n', "T")
        self.assertEqual(found.missed, {"a.py": [2]})
        for bad in (b"[]", b"null", b'{"a.py": 3}', b'{"a.py": [[1]]}', b"{"):
            found.take(b"ok\nT " + bad + b"\n", "T")
            self.assertIsNone(found.missed)


if __name__ == "__main__":
    unittest.main()
