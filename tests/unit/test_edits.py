"""Edits accept small, unambiguous slips and explain every other mistake."""

import unittest

from continuum_code.workspace.edits import EditError, changes

SOURCE = """class Cart:
    def total(self):
        value = 1
        return value

    def tax(self):
        value = 1
        return value * 2
"""


def edit(before, after, file="app.py"):
    return {"file": file, "before": before, "after": after}


class Edits(unittest.TestCase):
    def apply(self, *edits, files=None):
        return changes(files or {"app.py": SOURCE}, list(edits))

    def fails(self, *edits, files=None):
        with self.assertRaises(EditError) as caught:
            self.apply(*edits, files=files)
        return str(caught.exception)

    def test_unchanged_edit_does_not_lose_the_others(self):
        good = edit("return value * 2", "return value * 3")
        same = edit("class Cart:", "class Cart:")
        for edits in ([good, same], [same, good]):
            self.assertIn("value * 3", self.apply(*edits)["app.py"])
        self.assertIn("nothing would change", self.fails(same))

    def test_unchanged_edit_still_respects_protected_files(self):
        with self.assertRaisesRegex(ValueError, "protected"):
            self.apply(edit("a", "a", "test_app.py"))

    def test_deletes_whole_lines(self):
        result = self.apply(edit("        return value * 2", ""))["app.py"]
        self.assertTrue(result.endswith("    def tax(self):\n        value = 1\n"))
        self.assertIn(
            "empty", self.fails(edit("a = 1\n", ""), files={"app.py": "a = 1\n"})
        )

    def test_empty_package_file_and_dot_path(self):
        files = self.apply(edit("", "", "./pkg/__init__.py"))
        self.assertEqual(files["pkg/__init__.py"], "")
        self.assertIn("no content", self.fails(edit("", " ", "notes.txt")))

    def test_restores_lost_indentation(self):
        before = "def tax(self):\n    value = 1\n    return value * 2"
        after = "def tax(self):\n    if self:\n        return 3\n\n    return 0"
        result = self.apply(edit(before, after))["app.py"]
        self.assertIn(
            "    def tax(self):\n        if self:\n            return 3\n\n        return 0\n",
            result,
        )
        # Too much indentation is corrected in the same way.
        deep = "\n".join("    " + line for line in SOURCE.splitlines()[5:])
        result = self.apply(edit(deep, "        def tax(self):\n            return 9"))
        self.assertTrue(
            result["app.py"].endswith("    def tax(self):\n        return 9\n")
        )

    def test_whole_line_wins_over_the_start_of_a_longer_one(self):
        result = self.apply(edit("        return value", "        return 7"))
        self.assertEqual(result["app.py"].count("return 7\n"), 1)
        self.assertIn("return value * 2", result["app.py"])

    def test_never_guesses_between_places(self):
        message = self.fails(edit("value = 1", "value = 5"))
        self.assertIn("matches 2 places", message)
        self.assertIn("Edit 1, app.py", message)
        # Uneven indentation is not a plain shift, so it is not repaired.
        self.fails(edit("def tax(self):\nvalue = 1", "x"))

    def test_missing_text_quotes_the_current_lines(self):
        message = self.fails(edit("        return value * 22", "        return 1"))
        self.assertIn("does not match", message)
        self.assertIn("return value * 2\n", message + "\n")

    def test_joined_blank_lines_still_match_and_stay_in_the_file(self):
        source = (
            "import re\n\n\ndef one():\n    return 1\n\n\ndef two():\n    return 2\n"
        )
        before = "import re\n\ndef one():\n    return 1\n\ndef two():\n    return 2"
        after = before.replace("return 1", "return 3") + "\n\ndef last():\n    return 4"
        result = self.apply(edit(before, after), files={"app.py": source})["app.py"]
        self.assertEqual(
            result,
            source.replace("return 1", "return 3") + "\ndef last():\n    return 4\n",
        )
        # A blank line added on purpose is not lost.
        result = self.apply(
            edit("a = 1\nb = 2", "a = 1\n\nb = 2"), files={"app.py": "a = 1\nb = 2\n"}
        )
        self.assertEqual(result["app.py"], "a = 1\n\nb = 2\n")

    def test_later_lines_without_indentation(self):
        result = self.apply(
            edit("return value * 2", "value += 1\nreturn value * 2"),
        )["app.py"]
        self.assertTrue(
            result.endswith("        value += 1\n        return value * 2\n"), result
        )
        result = self.apply(
            edit("return value * 2", "value += 1\n        return value * 2"),
        )["app.py"]
        self.assertTrue(
            result.endswith("        value += 1\n        return value * 2\n")
        )

    def test_broken_code_is_explained(self):
        message = self.fails(edit("return value * 2", "return (value * 2"))
        self.assertIn("not be valid", message)
        self.assertIn("line 8", message)
        self.fails(edit("", "def x(:\n", "new.py"))
        self.fails(edit("1", "1,,", "a.json"), files={"a.json": '{"a": 1}'})
        # Files that were already broken, or are not Python, are left to the user.
        self.apply(edit("x", "y"), files={"app.py": "x = (\n"})
        self.apply(edit("x", "(((", "app.js"), files={"app.js": "x\n"})

    def test_other_mistakes_are_specific(self):
        self.assertIn("does not exist", self.fails(edit("a", "b", "missing.py")))
        self.assertIn("already exists", self.fails(edit("", "b")))
        self.assertIn("incomplete", self.fails({"file": "app.py"}))

    def test_windows_line_endings_survive(self):
        files = {"app.py": SOURCE.replace("\n", "\r\n")}
        result = self.apply(
            edit("def tax(self):\n    value = 1", "def tax(self):\n    value = 4"),
            files=files,
        )["app.py"]
        self.assertIn("        value = 4\r\n", result)
        self.assertEqual(result.count("\n"), result.count("\r\n"))

    def test_hidden_characters_can_stay_but_not_be_added(self):
        files = {"app.py": "name = 'a\u00a0b'\nother = 1\n"}
        result = self.apply(edit("other = 1", "other = 2"), files=files)["app.py"]
        self.assertIn("\u00a0", result)
        for bad in ("other = '\u00a0'", "other = '\u202e'", "other = '\x1b[2J'"):
            with self.assertRaisesRegex(ValueError, "hidden"):
                self.apply(edit("other = 1", bad), files=files)

    def test_final_refusals_are_not_retried(self):
        for bad in (
            edit("", "x", "../out.py"),
            edit("class Cart:", 'token = "ghp_' + "a" * 36 + '"'),
        ):
            with self.assertRaises(ValueError) as caught:
                self.apply(bad)
            self.assertNotIsInstance(caught.exception, EditError)


if __name__ == "__main__":
    unittest.main()
