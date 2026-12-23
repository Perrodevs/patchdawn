"""Approved checks inside the ordinary task flow. The model is simulated."""

import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.execution import (
    compiled_tests,
    dependencies,
    diagnostics,
    project_tests,
)

GOOD = "def total(a, b):\n    return a + b\n"
BAD = "def total(a, b):\n    return a + c\n"
TEST = "import unittest\nclass T(unittest.TestCase):\n def test_ok(self): pass\n"


def edit(old, new, name="shop.py"):
    return {
        "reply": "Done.",
        "read": "",
        "edits": [{"file": name, "before": old, "after": new}],
    }


class Checks(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        self.root = base / "shop"
        self.root.mkdir()
        self.program = base / "ruff"
        self.program.write_bytes(dependencies.MACH_O[0] + b"fake")
        self.enterContext(
            patch.object(diagnostics, "_ruff_program", return_value=self.program)
        )
        self.asked = []
        self.answer = lambda question: True
        self.enterContext(patch.object(app, "yes", side_effect=self.confirm))
        self.write("shop.py", GOOD)
        self.runs = 0
        self.enterContext(
            patch.object(project_tests, "execute", side_effect=self.execute)
        )

    def confirm(self, question):
        self.asked.append(question)
        return self.answer(question)

    def execute(self, plan, files, limit, label):
        """Stand in for Ruff. It reports the undefined name c."""
        self.assertEqual(label, "Ruff")
        self.runs += 1
        if "return a + c" in files["shop.py"]:
            return 1, "shop.py:2:16: F821 Undefined name `c`\nFound 1 error.\n"
        return 0, "All checks passed!\n"

    def write(self, name, text):
        (self.root / name).write_text(text)

    def session(self, approve=True):
        s = app.Session(self.root)
        self.addCleanup(s.store.db.close)
        if approve:
            self.command(s, "/check setup")
        self.asked.clear()
        return s

    def command(self, s, line):
        with redirect_stdout(StringIO()) as out:
            s.command(line)
        return out.getvalue()

    def run_task(self, s, *replies):
        with patch.object(app, "propose", side_effect=replies) as propose:
            return self.command(s, "Change total"), propose

    def test_nothing_changes_without_approval(self):
        s = self.session(approve=False)
        self.assertIn("No approved checks", self.command(s, "/check"))
        out, _ = self.run_task(s, edit(GOOD, BAD))
        self.assertEqual(self.runs, 0)
        self.assertNotIn("Checks ·", out)
        self.assertEqual((self.root / "shop.py").read_text(), BAD)

    def test_error_missed_by_tests_is_corrected_before_writing(self):
        self.write("test_shop.py", TEST)
        s = self.session()
        out, propose = self.run_task(s, edit(GOOD, BAD), edit("a + c", "b + a"))
        self.assertIn("× Checks · Ruff · 1 new error", out)
        self.assertIn("✓ Checks · Ruff · no new errors", out)
        error = propose.call_args_list[1].args[4]
        self.assertIn("shop.py:2: F821 Undefined name `c`", error)
        self.assertIn("> return a + c", error)
        self.assertIn("b + a", (self.root / "shop.py").read_text())
        self.assertRegex(self.asked[0], "Run unittest .* and Ruff in a restricted")
        # One permission covers every attempt of this task.
        self.assertEqual(len([q for q in self.asked if q.startswith("Run ")]), 1)

    def test_error_is_corrected_in_a_project_without_tests(self):
        s = self.session()
        out, _ = self.run_task(s, edit(GOOD, BAD), edit("a + c", "b + a"))
        self.assertIn("No compatible tests", out)
        self.assertIn("b + a", (self.root / "shop.py").read_text())

    def test_remaining_error_is_never_written_silently(self):
        s = self.session()
        s.mode = "direct"
        self.answer = lambda q: not q.startswith("The checks found")
        same = edit("return a + c", "return a + c ")
        self.run_task(s, edit(GOOD, BAD), same, same, same, same)
        self.assertEqual(self.asked[-1], "The checks found new errors. Apply anyway?")
        self.assertEqual((self.root / "shop.py").read_text(), GOOD)
        self.assertIn("▲ F821 Undefined name", self.command(s, "/diff"))

    def test_failed_checks_are_not_a_passing_result(self):
        self.write("test_shop.py", TEST)
        s = self.session()
        s.files = {**s.files, "shop.py": BAD}
        out = self.command(s, "/test")
        self.assertIn("× Verification failed", out)
        self.assertIs(s.history[-1]["pending_test"], False)

    def test_old_errors_do_not_block(self):
        self.write("shop.py", BAD)
        self.write("test_shop.py", TEST)
        s = self.session()
        out, _ = self.run_task(s, edit("def total", "# Sum\ndef total"))
        self.assertIn("no new errors · 1 problem already there", out)
        self.assertIn("# Sum", (self.root / "shop.py").read_text())

    def test_weaker_settings_need_a_new_permission(self):
        self.write("tsconfig.json", '{"strict": true}')
        s = self.session()
        change = edit("true", "false", "tsconfig.json")
        # The first proposal is wrong. The second also turns the check off.
        out, _ = self.run_task(s, edit(GOOD, BAD), change, edit("a + c", "a + b"))
        asked = [q for q in self.asked if q.startswith("Run Ruff")]
        self.assertEqual(len(asked), 2, out)
        self.asked.clear()
        self.write("shop.py", GOOD)
        self.write("test_shop.py", TEST)
        s = self.session()
        s.files = {**s.files, "shop.py": BAD}
        with redirect_stdout(StringIO()):
            self.assertTrue(s.authorize())
            s.files["tsconfig.json"] = "{}"
            with self.assertRaisesRegex(ValueError, "authorize again"):
                s.check()

    def test_changed_program_needs_a_new_approval(self):
        s = self.session()
        self.program.write_bytes(dependencies.MACH_O[0] + b"another")
        with self.assertRaisesRegex(ValueError, "Ruff changed since you approved"):
            self.command(s, "/check")
        self.assertEqual(self.runs, 0)
        self.command(s, "/check setup")
        self.assertIn("✓ Checks", self.command(s, "/check").replace("·  ", ""))
        self.command(s, "/check forget")
        self.assertIn("No approved checks", self.command(s, "/check"))

    def test_declining_runs_nothing(self):
        s = self.session(approve=False)
        self.answer = lambda q: False
        self.command(s, "/check setup")
        self.assertEqual(diagnostics.approved(s.store), [])
        self.answer = lambda q: True
        self.command(s, "/check setup")
        self.answer = lambda q: False
        self.assertIn("Not run", self.command(s, "/check"))
        self.assertEqual(self.runs, 0)

    def test_fix_sends_existing_errors_to_the_model(self):
        self.write("shop.py", BAD)
        s = self.session()
        with patch.object(app, "propose", side_effect=[edit("a + c", "a + b")]) as p:
            out = self.command(s, "/check fix")
        self.assertIn("F821", p.call_args.args[3])
        self.assertIn("1 fixed", out)
        self.assertEqual((self.root / "shop.py").read_text(), GOOD)

    def test_files_left_out_of_the_copy_are_not_errors(self):
        (self.root / "src").mkdir()
        self.write("src/login.ts", "")
        absent = diagnostics._absent
        make = lambda path, text: diagnostics.Finding("x", path, 1, 1, "", text)
        ts = "Cannot find module '{}' or its corresponding type declarations."
        for module in ("./login", "@/login"):
            found = make("src/a.ts", ts.format(module))
            self.assertEqual(absent(self.root, {}, found), "src/login.ts")
            self.assertIsNone(absent(self.root, {"src/login.ts": ""}, found))
        for module in ("./none", "react", "../../etc/passwd"):
            self.assertIsNone(
                absent(self.root, {}, make("src/a.ts", ts.format(module)))
            )
        self.write("src/net.rs", "")
        rust = make("src/lib.rs", "file not found for module `net`: help")
        self.assertEqual(absent(self.root, {}, rust), "src/net.rs")


@unittest.skipUnless(compiled_tests.executable("rust"), "Rust is optional")
class RealCargo(unittest.TestCase):
    def test_type_error_in_a_disposable_copy(self):
        cargo = Path(compiled_tests.executable("rust")).with_name("cargo")
        if not cargo.is_file() or not (compiled_tests.CLT / "usr/bin/clang").is_file():
            self.skipTest("Cargo and the Command Line Tools are optional")
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        root = base / "demo"
        (root / "src").mkdir(parents=True)
        (root / "Cargo.toml").write_text(
            '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'
        )
        (root / "Cargo.lock").write_text(
            'version = 3\n\n[[package]]\nname = "demo"\nversion = "0.1.0"\n'
        )
        (root / "src/lib.rs").write_text("pub fn size() -> u32 { 1 }\n")
        with (
            patch.object(app, "yes", return_value=True),
            redirect_stdout(StringIO()) as out,
        ):
            s = app.Session(root)
            self.addCleanup(s.store.db.close)
            s.command("/check setup")
            s.files = {"src/lib.rs": 'pub fn size() -> u32 { "x" }\n'}
            outcome = s.diagnose()
        self.assertEqual([f.code for f in outcome.errors], ["E0308"], out.getvalue())
        self.assertFalse((root / "target").exists())


if __name__ == "__main__":
    unittest.main()
