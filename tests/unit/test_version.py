"""The version number follows the changelog, and main never goes without one."""

import ast
import io
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools import version

ROOT = version.ROOT
CHANGES = """# PatchDawn changes

## Unreleased · Something (local)

{}

## 10.0.0 · Compatibility (local)

- Older.

## Unreleased · A world from long ago

- Kept as it was.
"""
PROGRAM = 'VERSION = "10.0.0"\n# Keep.\nHIGHLIGHTS = (\n    "Old.",\n)\nEND = 1\n'


def git(*args):
    done = subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False
    )
    return done.stdout.strip() if done.returncode == 0 else ""


class Numbers(unittest.TestCase):
    def project(self, *items):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, text in (
            (version.CHANGES, CHANGES.format("\n".join("- " + i for i in items))),
            (version.PROGRAM, PROGRAM),
            (version.REFERENCE, "**10.0.0 · macOS**\n\nSince 10.0.0.\n"),
        ):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, "utf-8")
        return root

    def run_tool(self, root, *args):
        with redirect_stdout(io.StringIO()) as output:
            version.main(list(args), root)
        return output.getvalue()

    def texts(self, root):
        return {
            p.relative_to(root).as_posix(): p.read_text("utf-8")
            for p in root.rglob("*.*")
            if p.is_file()
        }

    def test_only_fixes_raise_the_last_number(self):
        self.assertEqual(version.following("10.1.0", ["Fix a.", "Fixes b."]), "10.1.1")
        self.assertEqual(version.following("10.1.3", ["Fix a.", "Add b."]), "10.2.0")
        self.assertEqual(version.following("10.9.0", ["Fixture x."]), "10.10.0")

    def test_a_person_can_choose_a_higher_number(self):
        root = self.project("Adds a.")
        before = self.texts(root)
        self.assertIn("10.0.0 → 11.0.0", self.run_tool(root, "--as", "11.0.0"))
        self.assertEqual(self.texts(root), before)
        for bad in ("10.0.0", "9.9.9", "12", "12.0.x"):
            with self.assertRaises(SystemExit):
                self.run_tool(root, "--as", bad, "--apply")
        with self.assertRaises(SystemExit):
            self.run_tool(root, "11.0.0", "--apply")
        self.assertEqual(self.texts(root), before)
        self.run_tool(root, "--as", "11.0.0", "--apply")
        self.assertIn('VERSION = "11.0.0"', self.texts(root)[version.PROGRAM])

    def test_applies_once_and_only_when_asked(self):
        root = self.project('Say `/help "x"`. More detail.', "Two " + "x" * 80 + ".")
        before = self.texts(root)
        self.assertIn("10.0.0 → 10.1.0", self.run_tool(root))
        self.assertEqual(self.texts(root), before)
        self.run_tool(root, "--apply")
        after = self.texts(root)
        self.assertIn("## 10.1.0 · Something (local)", after[version.CHANGES])
        self.assertIn("## 10.0.0 · Compat", after[version.CHANGES])
        self.assertIn("**10.1.0 · macOS**\n\nSince 10.0.0.", after[version.REFERENCE])
        scope = {
            node.targets[0].id: ast.literal_eval(node.value)
            for node in ast.parse(after[version.PROGRAM]).body
        }
        self.assertEqual(
            scope, {"VERSION": "10.1.0", "HIGHLIGHTS": ('Say /help "x".',), "END": 1}
        )
        self.assertIn("nothing new", self.run_tool(root, "--apply"))
        self.assertEqual(self.texts(root), after)

    def test_a_problem_writes_nothing(self):
        for items in (["Breaking: drop x."], [], ["y" * 90 + "."]):
            with self.subTest(items=items):
                root = self.project(*items)
                before = self.texts(root)
                with self.assertRaises(SystemExit):
                    self.run_tool(root, "--apply")
                self.assertEqual(self.texts(root), before)


class OneLine(unittest.TestCase):
    def test_a_letter_with_one_line_is_replaced(self):
        text = 'A = 1\nHIGHLIGHTS = ("Only one.",)\nEND = 1\n'
        self.assertEqual(version.LETTER.subn("NEW", text), ("A = 1\nNEW\nEND = 1\n", 1))


class ThisCheckout(unittest.TestCase):
    def test_the_program_matches_the_changelog(self):
        changes = (ROOT / version.CHANGES).read_text("utf-8")
        numbered = [m[1] for m in version.HEADING.finditer(changes)]
        numbered = [n for n in numbered if n != "Unreleased"]
        program = (ROOT / version.PROGRAM).read_text("utf-8")
        self.assertEqual(version.current(program), numbered[0])
        version.plan(ROOT)

    @unittest.skipUnless(
        shutil.which("git") and (ROOT / ".git").exists(), "Needs the repository"
    )
    def test_main_never_keeps_changes_without_a_number(self):
        if git("branch", "--show-current") != "main":
            self.skipTest("Branches get their number when they reach main")
        program = (ROOT / version.PROGRAM).read_text("utf-8")
        if version.current(program) != version.current(
            git("show", "HEAD:" + version.PROGRAM)
        ):
            self.skipTest("The new number is waiting for its commit")
        fix = "Describe the change in CHANGELOG.md and run python3 -m tools.version --apply"
        changes = (ROOT / version.CHANGES).read_text("utf-8")
        self.assertIsNone(version.section(changes), fix)
        numbered = git(
            "log", "-1", "--format=%H", "-G^VERSION = ", "--", version.PROGRAM
        )
        self.assertTrue(numbered)
        later = git("diff", "--name-only", numbered, "HEAD", "--", "continuum_code")
        self.assertEqual(later, "", fix)


if __name__ == "__main__":
    unittest.main()
