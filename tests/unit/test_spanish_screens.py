"""Every text a person can see has Spanish, and what the AI reads stays in English."""

import ast
import os
import re
import tempfile
import unittest
from pathlib import Path
from string import Formatter
from unittest.mock import Mock, patch

from continuum_code.locales.es import MESSAGES
from continuum_code.locales.es_errors import ERRORS
from continuum_code.terminal import language

PACKAGE = Path(language.__file__).resolve().parents[1]
# Programs that run apart from the interface, and the exercises for the models.
APART = {"runner.py", "node_agent.py", "linux_sandbox.py", "selftest.py"}
APART |= {"eval_tasks.py", "es.py", "es_errors.py"}


def modules():
    for path in sorted(PACKAGE.rglob("*.py")):
        yield path, ast.parse(path.read_text(encoding="utf-8"))


def name(call):
    return getattr(call.func, "id", getattr(call.func, "attr", ""))


def literals(node):
    """The texts one argument can hold, also inside a choice."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.IfExp):
        yield from literals(node.body)
        yield from literals(node.orelse)


def example(node):
    """An error text with a neutral word in place of each value."""
    if isinstance(node, ast.JoinedStr):
        yield "".join(
            part.value if isinstance(part, ast.Constant) else "zz7"
            for part in node.values
        )
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        for left in example(node.left) or ():
            for right in example(node.right) or ():
                yield left + right
    elif isinstance(node, ast.IfExp):
        yield from example(node.body)
        yield from example(node.orelse)
    else:
        yield from literals(node)


class Screens(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=home, HOME=home))
        self.current = self.enterContext(
            patch.object(language, "current", return_value="es")
        )

    def test_every_translated_call_has_spanish(self):
        missing = []
        for path, tree in modules():
            for call in ast.walk(tree):
                if not isinstance(call, ast.Call) or name(call) not in ("t", "plural"):
                    continue
                for arg in call.args[: 1 if name(call) == "t" else 3]:
                    missing += [
                        f"{path.name}:{call.lineno} {text!r}"
                        for text in literals(arg)
                        if re.search("[A-Za-z]{2}", text) and text not in MESSAGES
                    ]
        self.assertEqual(missing, [])

    def test_every_error_has_spanish(self):
        missing, seen = [], 0
        for path, tree in modules():
            if path.name in APART or "worlds" in path.parts:
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Raise) or not isinstance(
                    node.exc, ast.Call
                ):
                    continue
                for arg in node.exc.args[:1]:
                    for text in example(arg):
                        words = text.replace("zz7", "")
                        if not re.search(r"[A-Za-z]{2,}.*[ .]", words):
                            continue
                        seen += 1
                        if language.said(text) == text:
                            missing.append(f"{path.name}:{node.lineno} {text!r}")
        self.assertGreater(seen, 800)
        self.assertEqual(missing, [])

    def test_templates_keep_every_value(self):
        for english, spanish in ERRORS.items():
            with self.subTest(english):
                fields = [
                    sorted(f for _, f, _, _ in Formatter().parse(text) if f)
                    for text in (english, spanish)
                ]
                self.assertEqual(*fields)

    def test_nothing_is_translated_while_a_module_loads(self):
        """The language can change later, and the installer loads some files alone."""
        early = []
        for path, tree in modules():
            todo = list(tree.body)
            while todo:
                node = todo.pop()
                if isinstance(
                    node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
                ):
                    todo += node.args.defaults if hasattr(node, "args") else []
                    continue
                if isinstance(node, ast.Call) and name(node) in ("t", "plural", "said"):
                    early.append(f"{path.name}:{node.lineno}")
                todo += ast.iter_child_nodes(node)
        self.assertEqual(early, [])

    def test_said_translates_values_forms_and_joined_texts(self):
        for english, spanish in (
            (
                "Permission expired. Use /fleet allow again.",
                "El permiso venció. Usa /fleet allow otra vez.",
            ),
            (
                "Use /hook, /hook add COMMAND {files} or /hook run.",
                "Usa /hook, /hook add COMANDO {files} o /hook run.",
            ),
            ("queued · failed", "en cola · falló"),
            ("  queued\n", "  en cola\n"),
        ):
            with self.subTest(english):
                self.assertEqual(language.said(english), spanish)

    def test_said_leaves_other_text_alone(self):
        for text in ("", "/Users/ana/NAME", "def f():\n    return 1", "x" * 3000, "42"):
            with self.subTest(text[:20]):
                self.assertEqual(language.said(text), text)
        self.current.return_value = "en"
        text = "Permission expired. Use /fleet allow again."
        self.assertEqual(language.said(text), text)

    def test_the_text_of_an_error_stays_english_for_the_ai(self):
        from continuum_code.workspace import edits

        files = {"app.py": "a = 1\na = 1\n"}
        for before in ("a = 1\n", "missing = 2\n"):
            edit = {"file": "app.py", "before": before, "after": "a = 2\n"}
            with self.subTest(before), self.assertRaises(edits.EditError) as caught:
                edits.changes(files, [edit])
            note = edits.retry_note(str(caught.exception))
            self.assertNotRegex(note, "[áéíóúñ¿]")
            self.assertNotEqual(language.said(caught.exception), str(caught.exception))

    def test_internal_words_do_not_change_with_the_language(self):
        """These values choose what the program does. Only their display is translated."""
        from continuum_code.core import assistant, checkup, profiles
        from continuum_code.terminal import console_view
        from continuum_code.workspace import project_index, project_map

        source = "import os\ndef one():\n    return os\n"
        kinds = {kind for kind, *_ in project_index.python_symbols(source)}
        self.assertLessEqual(kinds, set(project_index.KINDS))
        self.assertEqual(
            project_index.Index().focus({"a.py": source}, "one"), {"a.py": (0, 2)}
        )
        route = 'from django.urls import path\nurlpatterns = [path("x/", view)]\n'
        shown = {}
        for code in ("en", "es"):
            self.current.return_value = code
            found = project_map.build({"urls.py": route}, project_index.Index())
            shown[code] = [r[:1] for r in found.routes]
        self.assertEqual(shown["en"], shown["es"])

        chats = console_view.ChatFilter("word", "pending")
        choices = [key for key, _ in console_view.empty_choices(chats, 2)]
        self.assertEqual(choices, ["clear", "archived", "all", "profile"])
        self.assertEqual(profiles.choose("Balanced").name, "Balanced")
        self.assertTrue(profiles.choose("Companion").chat)

        # A server open to the network is a warning in any language.
        with patch.object(
            assistant.subprocess, "run", return_value=Mock(stdout="n*:1234\nn*:11434\n")
        ):
            self.assertEqual(checkup.exposed(None).mark, checkup.LOOK)


if __name__ == "__main__":
    unittest.main()
