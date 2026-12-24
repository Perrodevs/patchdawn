"""Help a local model recover from cut replies, failed edits and repeated mistakes."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from continuum_code.core import app
from continuum_code.memory.context_window import Budget
from continuum_code.models import providers
from continuum_code.models.providers import Model, ModelError
from continuum_code.workspace.edits import (
    Attempts,
    EditError,
    changes,
    failure_note,
)
from continuum_code.workspace.workspace import ends

GOOD = {"reply": "ok", "read": "", "edits": []}
CUT = ModelError("length", "The reply reached its limit.")
BROKEN = ModelError("reply", "Invalid response.")


class Replies(unittest.TestCase):
    def propose(self, *replies, model=None, task="fix it"):
        self.out = io.StringIO()
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(providers, "approve_cloud", return_value=True),
            patch.object(providers, "ask", side_effect=replies) as self.ask,
            redirect_stdout(self.out),
        ):
            return providers.propose(model or Model(), {"a.py": "x = 1\n"}, [], task)

    def test_a_cut_or_broken_reply_gets_one_more_request(self):
        for fault, words in ((CUT, "cut off"), (BROKEN, "not valid JSON")):
            with self.subTest(kind=fault.kind):
                self.assertEqual(self.propose(fault, GOOD)["reply"], "ok")
                first, second = self.ask.call_args_list
                self.assertNotIn(words, first.args[1][-1]["content"])
                self.assertIn(words, second.args[1][-1]["content"])
                self.assertIn("fix it", second.args[1][-1]["content"])
                self.assertEqual(first.args[1][:-1], second.args[1][:-1])
                self.assertIn("Asking once more", self.out.getvalue())

    def test_a_second_bad_reply_ends_the_request(self):
        with self.assertRaises(ModelError):
            self.propose(CUT, BROKEN, GOOD)
        self.assertEqual(self.ask.call_count, 2)

    def test_a_slow_server_and_paid_providers_are_not_asked_again(self):
        slow = ModelError("time", "Too slow.")
        for model, fault in ((Model(), slow), (Model("OpenAI", "gpt-x"), CUT)):
            with self.subTest(model=model.provider), self.assertRaises(ModelError):
                self.propose(fault, GOOD, model=model)
            self.assertEqual(self.ask.call_count, 1)

    def test_ollama_is_asked_not_to_reason(self):
        reply = {"message": {"content": json.dumps(GOOD)}}
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(providers, "request", return_value=reply) as request,
        ):
            providers.ask(Model("Ollama", "m"), [{"role": "user", "content": "x"}])
        self.assertIs(request.call_args.args[2]["think"], False)


class Hints(unittest.TestCase):
    def test_a_long_log_keeps_its_first_and_last_error(self):
        log = "FIRST cause\n" + "noise\n" * 900 + "LAST summary"
        note = failure_note(log)
        self.assertIn("FIRST cause", note)
        self.assertTrue(note.endswith("LAST summary"))
        for size in (100, 1200, 1800):
            for text in (log, "x" * 5000, "é\n" * 3000):
                self.assertLessEqual(len(ends(text, size)), size)
        self.assertEqual(ends("short", 100), "short")

    def explain(self, source, before, after):
        with self.assertRaises(EditError) as caught:
            changes(
                {"a.py": source}, [{"file": "a.py", "before": before, "after": after}]
            )
        return str(caught.exception)

    def test_the_whole_fragment_finds_the_right_function(self):
        body = "    total = 0\n    for n in values:\n        total {} n\n    return total\n"
        source = (
            "def first(values):\n"
            + body.format("+=")
            + "\n" * 2
            + "x = 1\n" * 30
            + "def second(values):\n"
            + body.format("-=")
        )
        text = self.explain(
            source,
            "    total = 0\n    for n in values:\n        total -= n * 2\n",
            "    total = 5\n",
        )
        self.assertIn("total -= n", text)
        self.assertNotIn("def first", text)

    def test_an_edit_that_is_already_applied_is_named(self):
        done = "def area(w, h):\n    return w * h\n"
        self.assertIn(
            "already contains after",
            self.explain(done, "def area(w, h):\n    return w + h * 3\n", done),
        )
        self.assertNotIn(
            "already contains after", self.explain("x = 1\n", "y = 22\n", "x = 1")
        )


class Repeats(unittest.TestCase):
    def test_only_the_same_result_counts(self):
        tried = Attempts()
        edit = [{"file": "a", "before": "1", "after": "2"}]
        self.assertFalse(tried.repeated({"a": "1"}, edit))
        self.assertFalse(tried.repeated({"a": "1"}, []))
        self.assertFalse(tried.repeated({"a": "2"}, edit))
        self.assertTrue(tried.repeated({"a": "1"}, edit))

    def test_the_chat_tells_the_model_that_it_repeats_itself(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, CONTINUUM_HOME=str(base / "data")))
        root = base / "project"
        root.mkdir()
        (root / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        self.enterContext(redirect_stdout(io.StringIO()))
        session = app.Session(root)
        session.model = Model()
        self.addCleanup(session.store.db.close)
        wrong = {
            "reply": "Fixed",
            "read": "",
            "edits": [
                {"file": "calc.py", "before": "return a * b * 7", "after": "return 0"}
            ],
        }
        with (
            patch.object(Budget, "for_model", return_value=Budget()),
            patch.object(
                providers,
                "ask",
                side_effect=lambda *a, **k: json.loads(json.dumps(wrong)),
            ) as ask,
            self.assertRaises(EditError),
        ):
            session.run("Fix the sum in calc.py")
        last = [call.args[1][-1]["content"] for call in ask.call_args_list]
        self.assertEqual(len(last), 3)
        self.assertNotIn("repeats a change", last[1])
        self.assertIn("repeats a change", last[2])


if __name__ == "__main__":
    unittest.main()
