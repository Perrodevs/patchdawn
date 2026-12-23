"""Reading, comparing and showing the output of installed checkers."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from continuum_code.core.app import diff_lines
from continuum_code.execution import diagnostics as d


def finding(message="bad", line=1, path="a.py", tool="ruff", error=True):
    return d.Finding(tool, path, line, 1, "E1", message, error)


class Reading(unittest.TestCase):
    def check(self, tool, text, *expected):
        found = d.parse(tool, text)
        self.assertEqual(
            [(f.path, f.line, f.code, f.message, f.error) for f in found],
            list(expected),
        )

    def test_typescript(self):
        self.check(
            "typescript",
            "src/app/(main)/page.tsx(3,5): error TS2322: Type 'a' is wrong.\n"
            "  Types of property 'x' are incompatible.\n"
            "error TS18003: No inputs were found.\nFound 2 errors.\n",
            ("src/app/(main)/page.tsx", 3, "TS2322", "Type 'a' is wrong.", True),
            ("", 0, "TS18003", "No inputs were found.", True),
        )

    def test_ruff(self):
        self.check(
            "ruff",
            "a.py:1:8: F401 [*] `os` imported but unused\n"
            "b.py:2:5: invalid-syntax: Expected an expression\n"
            "c.py:2:5: SyntaxError: Expected an expression\n"
            "Found 3 errors.\n[*] 1 fixable with the `--fix` option.\n",
            ("a.py", 1, "F401", "`os` imported but unused", True),
            ("b.py", 2, "invalid-syntax", "Expected an expression", True),
            ("c.py", 2, "SyntaxError", "Expected an expression", True),
        )

    def test_cargo(self):
        self.check(
            "cargo",
            "    Checking demo v0.1.0 (<copy>)\n"
            "src/lib.rs:1:24: error[E0308]: mismatched types: expected `u32`\n"
            "src/lib.rs:4:9: warning: unused variable: `x`\n"
            "src/lib.rs:4:9: warning: unused variable: `x`\n"
            "warning: `demo` (lib) generated 1 warning\n"
            "error: could not compile `demo` (lib) due to 1 previous error\n",
            ("src/lib.rs", 1, "E0308", "mismatched types: expected `u32`", True),
            ("src/lib.rs", 4, "", "unused variable: `x`", False),
        )


class Comparing(unittest.TestCase):
    def test_moved_problem_is_not_new(self):
        new, old, fixed = d._new(
            [finding(line=9)], [finding(line=1), finding("gone")], {}, {}
        )
        self.assertEqual((new, len(old), fixed), ([], 1, 1))

    def test_repeated_problem_points_at_the_changed_line(self):
        base = {"a.py": "same\n"}
        files = {"a.py": "same\nadded\n"}
        for order in ([1, 2], [2, 1]):
            found = [finding(line=n) for n in order]
            new, _, _ = d._new(found, [finding()], base, files)
            self.assertEqual([f.line for f in new], [2])

    def assess(self, runs, base=None, files=None):
        session = SimpleNamespace(root=None, checked_bases={})
        plan = SimpleNamespace(env={}, argv=("ruff",))
        with (
            patch.object(d, "current", return_value={"ruff": plan}),
            patch.object(d, "_run", side_effect=runs) as run,
            patch("builtins.print"),
        ):
            result = d.assess(session, base or {"a.py": "1"}, files or {"a.py": "2"})
        return result, run.call_count

    def test_clean_proposal_needs_one_run(self):
        result, runs = self.assess([([], [], ())])
        self.assertEqual((result.new, runs), ((), 1))
        self.assertIn("✓ Checks · Ruff · no new errors", next(d.lines(result)))

    def test_unknown_original_never_blocks(self):
        failed = ([], [("ruff", "bad settings")], ())
        result, runs = self.assess([([finding()], [], ()), failed])
        self.assertEqual((result.errors, runs), ((), 2))
        text = "\n".join(d.lines(result))
        self.assertIn("nothing was compared", text)
        self.assertNotIn("✓", text)

    def test_failure_without_findings_is_incomplete(self):
        with patch.object(
            d.project_tests, "execute", return_value=(2, "ruff failed\n  Bad TOML\n")
        ):
            found, unknown, _ = d._run(None, {"ruff": None}, {})
        self.assertEqual((found, unknown), ([], [("ruff", "Bad TOML")]))

    def test_hidden_checks_are_reported(self):
        old = {"a.py": "x = 1  # noqa\n", "b.ts": "f()\n", "c.rs": "fn a() {}\n"}
        new = {
            "a.py": "x = 1  # noqa\ny = 2  # type: ignore\n",
            "b.ts": "// @ts-expect-error\nf()\n",
            "c.rs": "#[allow(dead_code)]\nfn a() {}\n",
            "notes.md": "# noqa\n",
        }
        found = d.silenced(old, new)
        self.assertEqual(found, (("a.py", 2), ("b.ts", 1), ("c.rs", 1)))

    def test_settings_that_need_a_new_approval(self):
        for name in (
            "tsconfig.app.json",
            "web/tsconfig.json",
            ".ruff.toml",
            "build.rs",
        ):
            self.assertRegex(name, d.CONFIG)
        self.assertNotRegex("src/ruff_toml.py", d.CONFIG)


class Showing(unittest.TestCase):
    def test_problem_appears_under_its_line(self):
        old = "".join(f"line {n}\n" for n in range(1, 30))
        new = old.replace("line 2\n", "line 2\nbad\n").replace("line 25\n", "worse")
        found = [finding("first", 3), finding("second", 26), finding("far", 14)]
        rows = list(d.annotate(diff_lines("a.py", old, new), found))
        self.assertEqual(rows[rows.index("+bad") + 1], "  ▲ E1 first")
        after = rows.index("+worseline 26")
        self.assertEqual(rows[after + 1], "  ▲ E1 second")
        self.assertEqual(rows[-1], "  ▲ a.py:14:1 · E1 far")

    def test_note_for_the_model_is_bounded_and_has_the_line(self):
        found = [finding("m" * 500, n) for n in range(1, 50)]
        text = d.note(found, {"a.py": "x = 1\n" * 60})
        self.assertLess(len(text), 1010)
        self.assertIn("a.py:1: E1 m", text)
        self.assertIn("> x = 1", text)


if __name__ == "__main__":
    unittest.main()
